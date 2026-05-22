"""
Chunk, embed, and index earnings call transcripts (Voyage + Pinecone + PostgreSQL).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Optional
from uuid import UUID

import tiktoken
from sqlalchemy import delete, select, update
from voyageai import Client as VoyageClient

from backend.app.database import AsyncSessionLocal
from backend.app.models import Chunk, Transcript
from backend.app.pinecone_client import VECTOR_DIMENSION, ensure_embedding_index, get_index
from backend.workers.processing.filing_processor import (
    ENCODING,
    MAX_CHUNK_TOKENS,
    OVERLAP_TOKENS,
    VOYAGE_BATCH_DELAY_SEC,
    VOYAGE_BATCH_SIZE,
    VOYAGE_EMBED_RETRIES,
    VOYAGE_MODEL,
    _embed_batch_with_retry,
)
from backend.workers.transcripts.scraper import TranscriptData

logger = logging.getLogger(__name__)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass
class TranscriptChunkDraft:
    section_name: str
    speaker_name: Optional[str]
    speaker_title: Optional[str]
    chunk_index: int
    raw_text: str
    char_start: int
    char_end: int


def _split_long_turn(
    text: str,
    section_name: str,
    speaker_name: Optional[str],
    speaker_title: Optional[str],
    start_index: int,
    char_offset: int,
) -> tuple[list[TranscriptChunkDraft], int, int]:
    tokens = ENCODING.encode(text)
    if len(tokens) <= MAX_CHUNK_TOKENS:
        draft = TranscriptChunkDraft(
            section_name=section_name,
            speaker_name=speaker_name,
            speaker_title=speaker_title,
            chunk_index=start_index,
            raw_text=text,
            char_start=char_offset,
            char_end=char_offset + len(text),
        )
        return [draft], start_index + 1, char_offset + len(text)

    sentences = _SENTENCE_SPLIT.split(text)
    drafts: list[TranscriptChunkDraft] = []
    buf: list[str] = []
    buf_tokens = 0
    idx = start_index
    pos = char_offset

    for sentence in sentences:
        if not sentence.strip():
            continue
        stoks = len(ENCODING.encode(sentence))
        if buf and buf_tokens + stoks > MAX_CHUNK_TOKENS:
            chunk_text = " ".join(buf)
            drafts.append(
                TranscriptChunkDraft(
                    section_name=section_name,
                    speaker_name=speaker_name,
                    speaker_title=speaker_title,
                    chunk_index=idx,
                    raw_text=chunk_text,
                    char_start=pos,
                    char_end=pos + len(chunk_text),
                )
            )
            idx += 1
            pos += len(chunk_text)
            overlap = buf[-2:] if len(buf) >= 2 else buf[-1:]
            buf = overlap + [sentence]
            buf_tokens = len(ENCODING.encode(" ".join(buf)))
        else:
            buf.append(sentence)
            buf_tokens += stoks

    if buf:
        chunk_text = " ".join(buf)
        drafts.append(
            TranscriptChunkDraft(
                section_name=section_name,
                speaker_name=speaker_name,
                speaker_title=speaker_title,
                chunk_index=idx,
                raw_text=chunk_text,
                char_start=pos,
                char_end=pos + len(chunk_text),
            )
        )
        idx += 1
        pos += len(chunk_text)

    return drafts, idx, pos


def build_transcript_chunks(data: TranscriptData) -> list[TranscriptChunkDraft]:
    """Chunk by speaker turn; split long turns at sentence boundaries."""
    drafts: list[TranscriptChunkDraft] = []
    idx = 0
    pos = 0

    turns = data.speaker_turns
    if not turns:
        for section_name, body in (
            ("prepared_remarks", data.prepared_remarks),
            ("qa_section", data.qa_section),
        ):
            if not body:
                continue
            part, idx, pos = _split_long_turn(
                body, section_name, None, None, idx, pos
            )
            drafts.extend(part)
        return drafts

    for turn in turns:
        part, idx, pos = _split_long_turn(
            turn["text"],
            turn.get("section_name", "prepared_remarks"),
            turn.get("speaker_name"),
            turn.get("speaker_title"),
            idx,
            pos,
        )
        drafts.extend(part)

    return drafts


def _pinecone_metadata(
    transcript: Transcript,
    draft: TranscriptChunkDraft,
    chunk_id: UUID,
) -> dict[str, Any]:
    return {
        "ticker": transcript.ticker,
        "source_type": "transcript",
        "earnings_date": transcript.earnings_date.isoformat()
        if transcript.earnings_date
        else "",
        "fiscal_quarter": transcript.fiscal_quarter or "",
        "fiscal_year": transcript.fiscal_year or 0,
        "section_name": draft.section_name,
        "speaker_name": draft.speaker_name or "",
        "chunk_index": draft.chunk_index,
        "char_start": draft.char_start,
        "char_end": draft.char_end,
        "transcript_id": str(transcript.id),
        "chunk_id": str(chunk_id),
    }


async def process_transcript(
    transcript_id: UUID,
    data: Optional[TranscriptData] = None,
    *,
    voyage_batch_size: Optional[int] = None,
    voyage_batch_delay_sec: Optional[float] = None,
) -> dict[str, Any]:
    """
    Full transcript processing pipeline: chunk → embed → Pinecone → PostgreSQL.
    """
    voyage_key = os.getenv("VOYAGE_API_KEY", "").strip()
    if not voyage_key:
        raise RuntimeError("VOYAGE_API_KEY is not set")

    result: dict[str, Any] = {
        "transcript_id": str(transcript_id),
        "chunks_created": 0,
        "vectors_stored": 0,
        "success": False,
    }

    async with AsyncSessionLocal() as session:
        transcript = await session.scalar(
            select(Transcript).where(Transcript.id == transcript_id)
        )
        if transcript is None:
            result["error"] = "Transcript not found"
            return result

        if data is None:
            turns: list[dict[str, str]] = []
            if transcript.speaker_turns and isinstance(transcript.speaker_turns, list):
                turns = transcript.speaker_turns
            data = TranscriptData(
                ticker=transcript.ticker,
                company_name=transcript.company_name or transcript.ticker,
                earnings_date=transcript.earnings_date,
                fiscal_quarter=transcript.fiscal_quarter,
                fiscal_year=transcript.fiscal_year,
                call_type=transcript.call_type,
                raw_text=transcript.raw_text or "",
                prepared_remarks=transcript.prepared_remarks or "",
                qa_section=transcript.qa_section or "",
                source=transcript.source,
                source_url=transcript.source_url or "",
                accession_number=transcript.accession_number or "",
                speaker_turns=turns,
            )

        await session.execute(
            update(Transcript)
            .where(Transcript.id == transcript_id)
            .values(processing_status="processing")
        )
        await session.commit()

    drafts = build_transcript_chunks(data)
    if not drafts:
        async with AsyncSessionLocal() as session:
            await session.execute(
                update(Transcript)
                .where(Transcript.id == transcript_id)
                .values(processing_status="failed")
            )
            await session.commit()
        result["error"] = "No chunks produced"
        return result

    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(Chunk).where(Chunk.transcript_id == transcript_id)
        )
        await session.commit()

    ensure_embedding_index()
    index = get_index()
    chunk_rows: list[tuple[UUID, TranscriptChunkDraft]] = []

    async with AsyncSessionLocal() as session:
        transcript = await session.scalar(
            select(Transcript).where(Transcript.id == transcript_id)
        )
        assert transcript is not None
        for draft in drafts:
            chunk = Chunk(
                filing_id=None,
                transcript_id=transcript_id,
                source_type="transcript",
                ticker=transcript.ticker,
                section_name=draft.section_name,
                speaker_name=draft.speaker_name,
                speaker_title=draft.speaker_title,
                page_number=1,
                chunk_index=draft.chunk_index,
                raw_text=draft.raw_text,
                char_start=draft.char_start,
                char_end=draft.char_end,
                embedding_stored=False,
            )
            session.add(chunk)
            await session.flush()
            chunk_rows.append((chunk.id, draft))
        await session.commit()

    result["chunks_created"] = len(chunk_rows)
    stored = 0

    async with AsyncSessionLocal() as session:
        transcript = await session.scalar(
            select(Transcript).where(Transcript.id == transcript_id)
        )
        assert transcript is not None

        batch_size = (
            voyage_batch_size if voyage_batch_size is not None else VOYAGE_BATCH_SIZE
        )
        batch_delay = (
            voyage_batch_delay_sec
            if voyage_batch_delay_sec is not None
            else VOYAGE_BATCH_DELAY_SEC
        )

        for batch_start in range(0, len(chunk_rows), batch_size):
            batch = chunk_rows[batch_start : batch_start + batch_size]
            texts = [d.raw_text for _, d in batch]
            try:
                embeddings = await _embed_batch_with_retry(texts, voyage_key)
            except Exception as exc:
                logger.error("Transcript embedding batch failed: %s", exc)
                continue

            vectors: list[tuple[str, list[float], dict[str, Any]]] = []
            for (chunk_id, draft), embedding in zip(batch, embeddings):
                if len(embedding) != VECTOR_DIMENSION:
                    continue
                vectors.append(
                    (
                        str(chunk_id),
                        embedding,
                        _pinecone_metadata(transcript, draft, chunk_id),
                    )
                )

            try:
                index.upsert(vectors=vectors)
            except Exception as exc:
                logger.error("Pinecone upsert failed for transcript: %s", exc)
                continue

            async with AsyncSessionLocal() as inner:
                for chunk_id, _ in batch:
                    await inner.execute(
                        update(Chunk)
                        .where(Chunk.id == chunk_id)
                        .values(embedding_stored=True)
                    )
                await inner.commit()

            stored += len(batch)
            if batch_start + batch_size < len(chunk_rows):
                await asyncio.sleep(batch_delay)

    result["vectors_stored"] = stored
    result["success"] = stored == len(chunk_rows) and stored > 0

    status = "complete" if result["success"] else "failed"
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(Transcript)
            .where(Transcript.id == transcript_id)
            .values(processing_status=status)
        )
        await session.commit()

    from backend.app.rag.cache import invalidate_cache

    async with AsyncSessionLocal() as session:
        transcript = await session.scalar(
            select(Transcript).where(Transcript.id == transcript_id)
        )
        if transcript:
            await invalidate_cache(transcript.ticker)

    return result


async def process_transcript_by_url(source_url: str, ticker: str) -> dict[str, Any]:
    """Load pending transcript row by URL and process it."""
    async with AsyncSessionLocal() as session:
        transcript = await session.scalar(
            select(Transcript).where(Transcript.source_url == source_url)
        )
    if not transcript:
        return {"success": False, "error": "Transcript row not found"}
    return await process_transcript(transcript.id)
