"""
arq worker: parse SEC filings, chunk, embed, and store in Pinecone.

Job signature: process_filing(filing_id, ticker) on FILING_PROCESSING_QUEUE.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import tempfile
import time as time_module
from dataclasses import dataclass, field
from typing import Any, Final, Optional
from uuid import UUID

import tiktoken
from arq.connections import RedisSettings
from llama_parse import LlamaParse
from sqlalchemy import delete, select, update
from voyageai import Client as VoyageClient

from backend.app.database import (
    DB_WRITE_BREATHING_SEC,
    AsyncSessionLocal,
    engine,
)
from backend.app.models import Chunk, Company, Filing
from backend.app.pinecone_client import VECTOR_DIMENSION, ensure_embedding_index, get_index
from backend.app.redis_client import FILING_PROCESSING_QUEUE, REDIS_URL

logger = logging.getLogger(__name__)

VOYAGE_MODEL: Final[str] = os.getenv("VOYAGE_MODEL", "voyage-finance-2")
EMBEDDING_DIM: Final[int] = VECTOR_DIMENSION
VOYAGE_BATCH_SIZE: Final[int] = int(os.getenv("VOYAGE_BATCH_SIZE", "3"))
VOYAGE_BATCH_DELAY_SEC: Final[float] = float(os.getenv("VOYAGE_BATCH_DELAY_SEC", "21"))
FAST_EMBED_BATCH_SIZE: Final[int] = 32
FAST_EMBED_BATCH_DELAY_SEC: Final[float] = 0.5
VOYAGE_EMBED_RETRIES: Final[int] = 5
MIN_CHUNK_TOKENS: Final[int] = 400
MAX_CHUNK_TOKENS: Final[int] = 600
TARGET_CHUNK_TOKENS: Final[int] = 500
OVERLAP_TOKENS: Final[int] = 50
CHARS_PER_PAGE: Final[int] = 3000
LLAMAPARSE_RETRIES: Final[int] = 3
LOG_EVERY_N_CHUNKS: Final[int] = 10

ENCODING = tiktoken.get_encoding("cl100k_base")

# Optional markdown heading (#), bold (**), ITEM numbering, or ALL CAPS (via (?i)).
_MD_OPEN: Final[str] = r"(?:#{1,6}\s*|\*{1,2}\s*)?"
_MD_CLOSE: Final[str] = r"(?:\s*\*{1,2})?"
_PART_ITEM: Final[str] = r"(?:(?:part\s+[ivx]+[\.\s\-–:]*\s*)?(?:item\s+[\da-z]{1,3}[\.\s\-–:]*\s*)?)?"
_TRAIL: Final[str] = r"(?:\s*[-–—:]\s*[^\n]*)?"
_END: Final[str] = r"(?:\s*\.{1,2})?\s*$"


def _flex(words: list[str]) -> str:
    return r"\s+".join(re.escape(w) for w in words)


def _section_heading_pattern(*title_phrases: str, items: tuple[str, ...] = ()) -> re.Pattern[str]:
    """Build a line-anchored regex for LlamaParse markdown / SEC-style headings."""
    alts: list[str] = []
    for item in items:
        alts.append(rf"item\s+{re.escape(item)}[\.\s\-–:]*")
    for phrase in title_phrases:
        alts.append(_flex(phrase.lower().split()))
    body = "|".join(alts)
    return re.compile(
        rf"(?im)^"
        rf"(?!\s*\|)"  # skip table-of-contents rows
        rf"{_MD_OPEN}"
        rf"{_PART_ITEM}"
        rf"(?:{body})"
        rf"{_MD_CLOSE}"
        rf"{_TRAIL}"
        rf"{_END}"
    )


# Most specific patterns first (priority on duplicate line matches).
SECTION_PATTERNS: Final[list[tuple[str, re.Pattern[str]]]] = [
    (
        "Notes to Financial Statements",
        _section_heading_pattern(
            "notes to consolidated financial statements",
            "notes to financial statements",
            items=("8",),
        ),
    ),
    (
        "Quantitative Disclosures",
        _section_heading_pattern(
            "quantitative and qualitative disclosures about market risk",
            "quantitative and qualitative disclosures",
            "quantitative disclosures",
            items=("7a",),
        ),
    ),
    (
        "Management Discussion and Analysis",
        re.compile(
            rf"(?im)^"
            rf"(?!\s*\|)"
            rf"{_MD_OPEN}"
            rf"{_PART_ITEM}"
            rf"(?:item\s+7[\.\s\-–:]*|"
            rf"management['\u2019]?s\s+discussion\s+and\s+analysis"
            rf"(?:\s+of\s+financial\s+condition\s+and\s+results\s+of\s+operations)?)"
            rf"{_MD_CLOSE}"
            rf"{_TRAIL}"
            rf"{_END}"
        ),
    ),
    (
        "Risk Factors",
        _section_heading_pattern(
            "summary risk factors",
            "risk factors",
            items=("1a",),
        ),
    ),
    (
        "Financial Statements",
        _section_heading_pattern(
            "financial statements and supplementary data",
            "financial statements",
            items=("8",),
        ),
    ),
    (
        "Controls and Procedures",
        _section_heading_pattern(
            "controls and procedures",
            "disclosure controls and procedures",
            items=("9a",),
        ),
    ),
    (
        "Legal Proceedings",
        _section_heading_pattern("legal proceedings", items=("3",)),
    ),
    (
        "Properties",
        _section_heading_pattern("properties", items=("2",)),
    ),
    (
        "Executive Officers",
        _section_heading_pattern(
            "executive officers and directors",
            "executive officers",
            "directors executive officers and corporate governance",
            items=("10",),
        ),
    ),
    (
        "Market Information",
        _section_heading_pattern(
            "market for registrant's common equity related stockholder matters and issuer purchases of equity securities",
            "market for registrant's common equity",
            "market information",
            items=("5",),
        ),
    ),
    (
        "Exhibits",
        _section_heading_pattern(
            "exhibits and financial statement schedules",
            "exhibits",
            items=("15",),
        ),
    ),
    (
        "Signature",
        _section_heading_pattern("signatures", "signature"),
    ),
]

TABLE_LINE_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^(?:\s*\|[^|\n]+\|(?:[^|\n]+\|)+\s*|\s*\S+(?:\s{2,}\S+)+\s*)$",
    re.MULTILINE,
)


@dataclass
class TextSegment:
    """Contiguous region of cleaned text (prose or table)."""

    start: int
    end: int
    is_table: bool
    section_name: str


@dataclass
class ChunkDraft:
    section_name: str
    page_number: int
    chunk_index: int
    raw_text: str
    char_start: int
    char_end: int


@dataclass
class FilingStepTimings:
    """Per-filing wall-clock seconds for pipeline profiling."""

    efts_sec: float = 0.0
    browse_edgar_sec: float = 0.0
    primary_doc_sec: float = 0.0
    parse_clean_sec: float = 0.0
    postgres_filing_sec: float = 0.0
    build_chunks_sec: float = 0.0
    voyage_embed_sec: float = 0.0
    pinecone_upsert_sec: float = 0.0
    postgres_chunks_sec: float = 0.0
    voyage_rate_limit_sleep_sec: float = 0.0

    def total_sec(self) -> float:
        return (
            self.efts_sec
            + self.browse_edgar_sec
            + self.primary_doc_sec
            + self.parse_clean_sec
            + self.postgres_filing_sec
            + self.build_chunks_sec
            + self.voyage_embed_sec
            + self.pinecone_upsert_sec
            + self.postgres_chunks_sec
            + self.voyage_rate_limit_sleep_sec
        )


@dataclass
class ProcessingResult:
    filing_id: UUID
    ticker: str
    chunks_created: int = 0
    vectors_stored: int = 0
    sections_detected: list[str] = field(default_factory=list)
    chunk_token_counts: list[int] = field(default_factory=list)
    cleaned_text: str = ""
    success: bool = False
    error: Optional[str] = None
    step_timings: Optional[FilingStepTimings] = None


def _page_number(char_pos: int) -> int:
    return max(1, char_pos // CHARS_PER_PAGE + 1)


def _accept_section_hit(text: str, pos: int, name: str) -> bool:
    """Filter false-positive headings (TOC index pages, early signature blocks)."""
    length = len(text)
    line_end = text.find("\n", pos)
    line = text[pos : line_end if line_end != -1 else length]

    if line.strip().startswith("|"):
        return False

    if name == "Signature":
        if pos < length * 0.85:
            window = text[pos : pos + 300]
            if re.search(r"index to consolidated|F-\d", window, re.I):
                return False
            return False
        return True

    if name == "Financial Statements" and re.search(r"(?i)item\s+1[\.\s]", line):
        if not re.search(r"(?i)item\s+8", line):
            return False

    return True


def _detect_section_spans(text: str) -> list[tuple[int, str]]:
    """Return (char_offset, section_name) sorted by position."""
    by_pos: dict[int, tuple[int, str]] = {}
    for priority, (name, pattern) in enumerate(SECTION_PATTERNS):
        for match in pattern.finditer(text):
            pos = match.start()
            if not _accept_section_hit(text, pos, name):
                continue
            existing = by_pos.get(pos)
            if existing is None or priority < existing[0]:
                by_pos[pos] = (priority, name)
    hits = [(pos, name) for pos, (_, name) in sorted(by_pos.items())]
    return hits


def section_name_at(text: str, char_pos: int) -> str:
    """Section label for a character offset in cleaned filing text."""
    return _section_at(_detect_section_spans(text), char_pos)


def _section_at(sections: list[tuple[int, str]], char_pos: int) -> str:
    current = "General"
    for offset, name in sections:
        if offset > char_pos:
            break
        current = name
    return current


def _is_table_line(line: str) -> bool:
    if "|" in line and line.count("|") >= 2:
        return True
    if re.search(r"\s{2,}", line) and len(line.split()) >= 3:
        return True
    return bool(TABLE_LINE_PATTERN.match(line))


def _build_segments(text: str) -> list[TextSegment]:
    """Split text into prose/table segments with section labels."""
    sections = _detect_section_spans(text)
    segments: list[TextSegment] = []
    lines = text.splitlines(keepends=True)
    pos = 0
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip("\n")

        if stripped and _is_table_line(stripped):
            table_start = pos
            j = i
            p = pos
            while j < len(lines):
                s = lines[j].rstrip("\n")
                if not s or not _is_table_line(s):
                    break
                p += len(lines[j])
                j += 1
            segments.append(
                TextSegment(
                    start=table_start,
                    end=p,
                    is_table=True,
                    section_name=_section_at(sections, table_start),
                )
            )
            i = j
            pos = p
            continue

        prose_start = pos
        j = i
        p = pos
        while j < len(lines):
            s = lines[j].rstrip("\n")
            if s and _is_table_line(s):
                break
            p += len(lines[j])
            j += 1
        if p > prose_start:
            segments.append(
                TextSegment(
                    start=prose_start,
                    end=p,
                    is_table=False,
                    section_name=_section_at(sections, prose_start),
                )
            )
        i = j
        pos = p

    if not segments and text:
        segments.append(
            TextSegment(
                start=0,
                end=len(text),
                is_table=False,
                section_name=_section_at(sections, 0),
            )
        )

    return segments


def _token_span_char_bounds(text: str, token_ids: list[int], start_tok: int, end_tok: int) -> tuple[int, int]:
    """Map token range to exact character offsets in *text*."""
    char_start = len(ENCODING.decode(token_ids[:start_tok]))
    char_end = len(ENCODING.decode(token_ids[:end_tok]))
    return char_start, char_end


def _chunk_prose_segment(
    text: str,
    segment: TextSegment,
    start_chunk_index: int,
) -> list[ChunkDraft]:
    """Chunk prose with overlapping token windows."""
    seg_text = text[segment.start : segment.end]
    seg_tokens = ENCODING.encode(seg_text)
    if not seg_tokens:
        return []

    drafts: list[ChunkDraft] = []
    cursor = 0
    chunk_index = start_chunk_index

    while cursor < len(seg_tokens):
        remaining = len(seg_tokens) - cursor
        if remaining <= MAX_CHUNK_TOKENS:
            window_end = len(seg_tokens)
        else:
            window_end = cursor + MAX_CHUNK_TOKENS
            preferred = cursor + TARGET_CHUNK_TOKENS
            if preferred - cursor >= MIN_CHUNK_TOKENS:
                window_end = preferred

        if window_end <= cursor:
            break

        local_start, local_end = _token_span_char_bounds(seg_text, seg_tokens, cursor, window_end)
        char_start = segment.start + local_start
        char_end = segment.start + local_end
        chunk_text = text[char_start:char_end]
        if not chunk_text.strip():
            break

        drafts.append(
            ChunkDraft(
                section_name=segment.section_name,
                page_number=_page_number(char_start),
                chunk_index=chunk_index,
                raw_text=chunk_text,
                char_start=char_start,
                char_end=char_end,
            )
        )
        chunk_index += 1

        if window_end >= len(seg_tokens):
            break
        cursor = max(cursor + 1, window_end - OVERLAP_TOKENS)

    return drafts


def _chunk_table_segment(text: str, segment: TextSegment, chunk_index: int) -> list[ChunkDraft]:
    """Keep entire table as one chunk."""
    chunk_text = text[segment.start : segment.end]
    if not chunk_text.strip():
        return []
    return [
        ChunkDraft(
            section_name=segment.section_name,
            page_number=_page_number(segment.start),
            chunk_index=chunk_index,
            raw_text=chunk_text,
            char_start=segment.start,
            char_end=segment.end,
        )
    ]


def build_chunks(cleaned_text: str) -> list[ChunkDraft]:
    """Detect sections/tables and build overlapping chunks with exact char offsets."""
    segments = _build_segments(cleaned_text)
    drafts: list[ChunkDraft] = []
    chunk_index = 0

    for segment in segments:
        if segment.is_table:
            table_chunks = _chunk_table_segment(cleaned_text, segment, chunk_index)
            drafts.extend(table_chunks)
            chunk_index += len(table_chunks)
        else:
            prose_chunks = _chunk_prose_segment(cleaned_text, segment, chunk_index)
            drafts.extend(prose_chunks)
            chunk_index += len(prose_chunks)

    return drafts


async def parse_with_llamaparse(raw_text: str, api_key: str) -> str:
    """Send raw filing text through LlamaParse; return cleaned markdown/text."""
    last_error: Optional[Exception] = None
    for attempt in range(LLAMAPARSE_RETRIES):
        tmp_path: Optional[str] = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".htm",
                delete=False,
                encoding="utf-8",
            ) as tmp:
                tmp.write(raw_text)
                tmp_path = tmp.name

            parser = LlamaParse(
                api_key=api_key,
                verbose=False,
                language="en",
            )
            job = await parser.aparse(tmp_path)
            if hasattr(job, "aget_markdown"):
                cleaned = await job.aget_markdown()
            elif hasattr(job, "aget_text"):
                cleaned = await job.aget_text()
            else:
                docs = await parser.aload_data(tmp_path)
                cleaned = "\n\n".join(doc.text for doc in docs if getattr(doc, "text", None))

            if not cleaned or not cleaned.strip():
                raise ValueError("LlamaParse returned empty text")

            return cleaned
        except Exception as exc:
            last_error = exc
            backoff = 2**attempt
            logger.warning(
                "LlamaParse attempt %s/%s failed: %s; retrying in %ss",
                attempt + 1,
                LLAMAPARSE_RETRIES,
                exc,
                backoff,
            )
            if attempt < LLAMAPARSE_RETRIES - 1:
                await asyncio.sleep(backoff)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    assert last_error is not None
    raise last_error


def _embed_batch(texts: list[str], api_key: str) -> list[list[float]]:
    client = VoyageClient(api_key=api_key)
    result = client.embed(texts, model=VOYAGE_MODEL, input_type="document")
    embeddings = result.embeddings
    if embeddings and len(embeddings[0]) != EMBEDDING_DIM:
        raise ValueError(
            f"Model {VOYAGE_MODEL!r} returned {len(embeddings[0])}-dim embeddings; "
            f"expected {EMBEDDING_DIM} (set PINECONE_DIMENSION in .env)"
        )
    return embeddings


async def _embed_batch_with_retry(texts: list[str], api_key: str) -> list[list[float]]:
    last_error: Optional[Exception] = None
    for attempt in range(VOYAGE_EMBED_RETRIES):
        try:
            return await asyncio.to_thread(_embed_batch, texts, api_key)
        except Exception as exc:
            last_error = exc
            msg = str(exc).lower()
            if "rate limit" in msg or "rpm" in msg or "tpm" in msg or "payment method" in msg:
                wait = VOYAGE_BATCH_DELAY_SEC * (attempt + 1)
                logger.warning(
                    "Voyage rate limit (attempt %s/%s), waiting %ss: %s",
                    attempt + 1,
                    VOYAGE_EMBED_RETRIES,
                    wait,
                    exc,
                )
                await asyncio.sleep(wait)
                continue
            raise
    assert last_error is not None
    raise last_error


def _pinecone_metadata(filing: Filing, draft: ChunkDraft, chunk_id: UUID) -> dict[str, Any]:
    return {
        "ticker": filing.ticker,
        "source_type": "filing",
        "filing_type": filing.filing_type or "",
        "fiscal_period": filing.fiscal_period or "",
        "filed_at": filing.filed_at.isoformat() if filing.filed_at else "",
        "section_name": draft.section_name,
        "page_number": draft.page_number,
        "filing_id": str(filing.id),
        "chunk_index": draft.chunk_index,
        "char_start": draft.char_start,
        "char_end": draft.char_end,
        "chunk_id": str(chunk_id),
    }


async def _set_filing_status(filing_id: UUID, status: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(Filing)
            .where(Filing.id == filing_id)
            .values(processing_status=status)
        )
        await session.commit()
    await asyncio.sleep(DB_WRITE_BREATHING_SEC)


async def process_filing_record(
    filing_id: UUID,
    ticker: str,
    *,
    cleaned_text: Optional[str] = None,
    parse_method: str = "LlamaParse",
    step_timings: Optional[FilingStepTimings] = None,
    voyage_batch_size: Optional[int] = None,
    voyage_batch_delay_sec: Optional[float] = None,
) -> ProcessingResult:
    """Full pipeline for one filing (usable from arq worker or tests).

    When *cleaned_text* is provided (e.g. historical cheap-parse seed), LlamaParse is
    skipped and the text is chunked directly. *parse_method* is logged for observability.
    """
    result = ProcessingResult(filing_id=filing_id, ticker=ticker)
    llamaparse_key = os.getenv("LLAMAPARSE_API_KEY", "").strip()
    voyage_key = os.getenv("VOYAGE_API_KEY", "").strip()

    if not voyage_key:
        result.error = "VOYAGE_API_KEY must be set"
        await _set_filing_status(filing_id, "failed")
        return result

    if cleaned_text is None and not llamaparse_key:
        result.error = "LLAMAPARSE_API_KEY must be set (or pass cleaned_text)"
        await _set_filing_status(filing_id, "failed")
        return result

    try:
        async with AsyncSessionLocal() as session:
            filing_result = await session.execute(
                select(Filing).where(Filing.id == filing_id)
            )
            filing = filing_result.scalar_one_or_none()

        if filing is None:
            result.error = f"Filing {filing_id} not found"
            return result

        if not filing.raw_text:
            result.error = "Filing raw_text is empty"
            await _set_filing_status(filing_id, "failed")
            return result

        filing_type_upper = (filing.filing_type or "").upper()
        if filing_type_upper.startswith("4"):
            from backend.workers.insider.monitor import handle_form4_filing

            insider_summary = await handle_form4_filing(filing_id, ticker)
            result.success = insider_summary.get("processed", 0) >= 0
            result.error = insider_summary.get("error")
            return result

        logger.info(
            "Processing filing %s (%s) — parse method: %s — %s chars raw text",
            filing_id,
            ticker,
            parse_method,
            len(filing.raw_text),
        )

        if cleaned_text is not None:
            parsed_text = cleaned_text
            result.cleaned_text = parsed_text
            logger.info(
                "%s complete — %s chars cleaned text",
                parse_method,
                len(parsed_text),
            )
        else:
            parsed_text = await parse_with_llamaparse(filing.raw_text, llamaparse_key)
            result.cleaned_text = parsed_text
            logger.info("LlamaParse complete — %s chars cleaned text", len(parsed_text))

        cleaned_text = parsed_text

        t_chunks = time_module.perf_counter()
        drafts = build_chunks(cleaned_text)
        if step_timings is not None:
            step_timings.build_chunks_sec = time_module.perf_counter() - t_chunks
        if not drafts:
            result.error = "No chunks produced from cleaned text"
            await _set_filing_status(filing_id, "failed")
            return result

        result.sections_detected = sorted({d.section_name for d in drafts})
        result.chunk_token_counts = [len(ENCODING.encode(d.raw_text)) for d in drafts]

        async with AsyncSessionLocal() as session:
            await session.execute(delete(Chunk).where(Chunk.filing_id == filing_id))
            await session.commit()
        await asyncio.sleep(DB_WRITE_BREATHING_SEC)

        ensure_embedding_index()
        index = get_index()
        stored_vectors = 0
        chunk_rows: list[tuple[UUID, ChunkDraft]] = []

        # Insert all chunk rows first
        t_pg_chunks = time_module.perf_counter()
        async with AsyncSessionLocal() as session:
            for draft in drafts:
                chunk = Chunk(
                    filing_id=filing_id,
                    source_type="filing",
                    ticker=ticker,
                    section_name=draft.section_name,
                    page_number=draft.page_number,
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
        await asyncio.sleep(DB_WRITE_BREATHING_SEC)
        if step_timings is not None:
            step_timings.postgres_chunks_sec = time_module.perf_counter() - t_pg_chunks

        result.chunks_created = len(chunk_rows)

        batch_size = (
            voyage_batch_size if voyage_batch_size is not None else VOYAGE_BATCH_SIZE
        )
        batch_delay = (
            voyage_batch_delay_sec
            if voyage_batch_delay_sec is not None
            else VOYAGE_BATCH_DELAY_SEC
        )

        for batch_start in range(0, len(chunk_rows), batch_size):
            batch_rows = chunk_rows[batch_start : batch_start + batch_size]
            batch_texts = [draft.raw_text for _, draft in batch_rows]
            try:
                t_voyage = time_module.perf_counter()
                embeddings = await _embed_batch_with_retry(batch_texts, voyage_key)
                if step_timings is not None:
                    step_timings.voyage_embed_sec += (
                        time_module.perf_counter() - t_voyage
                    )
            except Exception as exc:
                logger.error(
                    "Embedding batch failed at index %s: %s",
                    batch_start,
                    exc,
                )
                continue

            vectors: list[tuple[str, list[float], dict[str, Any]]] = []
            for (chunk_id, draft), embedding in zip(batch_rows, embeddings):
                vectors.append(
                    (
                        str(chunk_id),
                        embedding,
                        _pinecone_metadata(filing, draft, chunk_id),
                    )
                )

            try:
                t_pinecone = time_module.perf_counter()
                index.upsert(vectors=vectors)
                if step_timings is not None:
                    step_timings.pinecone_upsert_sec += (
                        time_module.perf_counter() - t_pinecone
                    )
            except Exception as exc:
                logger.error("Pinecone upsert failed: %s", exc)
                continue
            await asyncio.sleep(DB_WRITE_BREATHING_SEC)

            async with AsyncSessionLocal() as session:
                for chunk_id, _ in batch_rows:
                    await session.execute(
                        update(Chunk)
                        .where(Chunk.id == chunk_id)
                        .values(embedding_stored=True)
                    )
                await session.commit()
            await asyncio.sleep(DB_WRITE_BREATHING_SEC)

            stored_vectors += len(batch_rows)

            if batch_start + batch_size < len(chunk_rows):
                await asyncio.sleep(batch_delay)
                if step_timings is not None:
                    step_timings.voyage_rate_limit_sleep_sec += batch_delay

            processed = min(batch_start + batch_size, len(chunk_rows))
            if processed % LOG_EVERY_N_CHUNKS == 0 or processed == len(chunk_rows):
                logger.info(
                    "Progress: %s / %s chunks embedded and stored",
                    processed,
                    len(chunk_rows),
                )

        result.vectors_stored = stored_vectors
        result.success = (
            result.chunks_created > 0 and result.vectors_stored == result.chunks_created
        )

        if result.success:
            from backend.app.rag.cache import invalidate_cache
            from backend.workers.alerts.engine import process_new_filing_alert

            await invalidate_cache(ticker)
            async with AsyncSessionLocal() as session:
                await session.execute(
                    update(Filing)
                    .where(Filing.id == filing_id)
                    .values(processing_status="complete")
                )
                if filing.filed_at:
                    await session.execute(
                        update(Company)
                        .where(Company.ticker == ticker)
                        .values(last_filing_date=filing.filed_at)
                    )
                await session.commit()
            await asyncio.sleep(DB_WRITE_BREATHING_SEC)

            try:
                from backend.app.health_scores import calculate_health_score

                await calculate_health_score(ticker, filing_id)
            except Exception as health_exc:
                logger.exception(
                    "Health score failed for filing %s (filing still complete): %s",
                    filing_id,
                    health_exc,
                )

            try:
                await process_new_filing_alert(ticker, filing_id)
            except Exception as alert_exc:
                logger.exception(
                    "Alert engine failed for filing %s (filing still complete): %s",
                    filing_id,
                    alert_exc,
                )
        else:
            result.error = result.error or (
                f"Only {result.vectors_stored}/{result.chunks_created} vectors stored"
            )
            await _set_filing_status(filing_id, "failed")

        result.step_timings = step_timings
        logger.info(
            "Filing %s %s — %s chunks, %s vectors stored",
            filing_id,
            "complete" if result.success else "failed",
            result.chunks_created,
            result.vectors_stored,
        )
        return result

    except Exception as exc:
        logger.exception("Filing processing failed for %s: %s", filing_id, exc)
        result.error = str(exc)
        await _set_filing_status(filing_id, "failed")
        return result


async def process_filing(ctx: dict[str, Any], filing_id: str, ticker: str) -> None:
    """arq job entry point."""
    await process_filing_record(UUID(filing_id), ticker)


async def on_demand_build(ctx: dict[str, Any], ticker: str) -> None:
    """arq job: ingest and queue recent filings for a ticker."""
    from backend.app.on_demand_build import run_on_demand_build

    await run_on_demand_build(ticker)


class WorkerSettings:
    """arq worker configuration: arq backend.workers.processing.filing_processor.WorkerSettings"""

    functions = [process_filing, on_demand_build]
    redis_settings = RedisSettings.from_dsn(REDIS_URL)
    queue_name = FILING_PROCESSING_QUEUE
    max_jobs = 2
    job_timeout = 3600


async def shutdown(ctx: dict[str, Any]) -> None:
    await engine.dispose()
