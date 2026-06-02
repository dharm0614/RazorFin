"""Core RAG pipeline: embed, retrieve, generate, cite, and build receipts."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any, Optional, Sequence
from uuid import UUID

import anthropic
from sqlalchemy import select
from voyageai import Client as VoyageClient

from backend.app.database import AsyncSessionLocal
from backend.app.models import Chunk
from backend.app.pinecone_client import VECTOR_DIMENSION, get_index
from backend.app.rag.cache import cache_response, get_cached_response
from backend.app.rag.receipts import build_receipts
from backend.app.rag.system_prompt import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

VOYAGE_MODEL = os.getenv("VOYAGE_MODEL", "voyage-finance-2")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
TOP_K = 8
MAX_TOKENS = 1000

_CITE_PATTERN = re.compile(
    r"\[CITE:([0-9a-fA-F\-]{36})\]|CITE:([0-9a-fA-F\-]{36})",
)

DEFAULT_SOURCE_TYPES: tuple[str, ...] = ("filing", "transcript", "insider")


def _embed_question_sync(question: str, api_key: str) -> list[float]:
    client = VoyageClient(api_key=api_key)
    result = client.embed(
        [question],
        model=VOYAGE_MODEL,
        input_type="query",
    )
    vector = result.embeddings[0]
    if len(vector) != VECTOR_DIMENSION:
        raise ValueError(
            f"Expected {VECTOR_DIMENSION}-dim query embedding, got {len(vector)}"
        )
    return vector


async def embed_question(question: str) -> list[float]:
    api_key = os.getenv("VOYAGE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("VOYAGE_API_KEY is not set")
    return await asyncio.to_thread(_embed_question_sync, question, api_key)


def _parse_cited_chunk_ids(answer: str) -> list[UUID]:
    seen: set[str] = set()
    ids: list[UUID] = []
    for match in _CITE_PATTERN.finditer(answer):
        raw = match.group(1) or match.group(2)
        if raw and raw not in seen:
            seen.add(raw)
            try:
                ids.append(UUID(raw))
            except ValueError:
                logger.warning("Invalid citation chunk id: %s", raw)
    return ids


def _normalize_source_types(
    source_types: Optional[Sequence[str]],
) -> list[str]:
    if not source_types:
        return list(DEFAULT_SOURCE_TYPES)
    normalized = []
    for st in source_types:
        key = st.strip().lower()
        if key in DEFAULT_SOURCE_TYPES and key not in normalized:
            normalized.append(key)
    return normalized or list(DEFAULT_SOURCE_TYPES)


def _chunk_header(chunk: Chunk) -> str:
    source = chunk.source_type or "filing"
    if source == "transcript":
        speaker = chunk.speaker_name or "Speaker"
        title = chunk.speaker_title or ""
        section = chunk.section_name or "transcript"
        return (
            f"TRANSCRIPT | {speaker}"
            f"{f' ({title})' if title else ''} | {section}"
        )
    if source == "insider":
        return f"INSIDER | {chunk.section_name or 'Form 4'}"
    return (
        f"FILING | Section: {chunk.section_name or 'General'} | "
        f"Page: {chunk.page_number or 1}"
    )


def _build_user_message(question: str, chunks: list[Chunk]) -> str:
    parts = [
        "Answer the subscriber's question using only the passages below.",
        "",
        f"QUESTION: {question}",
        "",
        "SOURCE PASSAGES:",
    ]
    for chunk in chunks:
        parts.append(
            f"\nCHUNK [{chunk.id}] | {_chunk_header(chunk)}\n{chunk.raw_text or ''}"
        )
    return "\n".join(parts)


async def _query_pinecone(
    question_vector: list[float],
    ticker: str,
    filing_type: Optional[str],
    source_types: list[str],
    filing_id: Optional[str] = None,
) -> list[Any]:
    index = get_index()
    ticker_upper = ticker.upper()
    filters: dict[str, Any] = {
        "ticker": {"$eq": ticker_upper},
        "source_type": {"$in": source_types},
    }
    if filing_type:
        filters["filing_type"] = {"$eq": filing_type}
    if filing_id:
        filters["filing_id"] = {"$eq": filing_id}

    result = await asyncio.to_thread(
        index.query,
        vector=question_vector,
        top_k=TOP_K,
        include_metadata=True,
        filter=filters,
    )
    return list(result.matches or [])


async def _fetch_chunks(chunk_ids: list[UUID]) -> list[Chunk]:
    if not chunk_ids:
        return []
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Chunk).where(Chunk.id.in_(chunk_ids))
        )
        rows = list(result.scalars().all())
    order = {cid: i for i, cid in enumerate(chunk_ids)}
    rows.sort(key=lambda c: order.get(c.id, 999))
    return rows


async def _call_claude(user_message: str) -> str:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    parts: list[str] = []
    for block in response.content:
        if block.type == "text":
            parts.append(block.text)
    return "".join(parts)


async def run_rag_query(
    question: str,
    ticker: str,
    user_id: UUID,
    filing_type: Optional[str] = None,
    filing_id: Optional[str] = None,
    source_types: Optional[Sequence[str]] = None,
    *,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Run the full RAG pipeline for a subscriber question against a ticker's sources.

    Steps: embed question → Pinecone top-8 → fetch chunks → Claude → citations → receipts.
    """
    _ = user_id
    resolved_sources = _normalize_source_types(source_types)
    if filing_id:
        resolved_sources = ["filing"]

    question_vector = await embed_question(question)

    ticker_upper = ticker.upper()
    if use_cache and not filing_id:
        cached = await get_cached_response(question_vector, ticker_upper)
        if cached is not None:
            answer = str(cached.get("answer", "")).lower()
            if (
                "no passages were provided" in answer
                or "share the specific sec" in answer
                or "please share" in answer
            ):
                cached = None
            else:
                return cached

    matches = await _query_pinecone(
        question_vector, ticker, filing_type, resolved_sources, filing_id=filing_id
    )
    if not matches and ticker and not filing_id:
        index = get_index()
        result = await asyncio.to_thread(
            index.query,
            vector=question_vector,
            top_k=TOP_K,
            include_metadata=True,
            filter={"ticker": {"$eq": ticker_upper}},
        )
        matches = list(result.matches or [])
        logger.info(
            "Pinecone broad ticker retry for %s returned %s matches",
            ticker,
            len(matches),
        )

    chunk_ids: list[UUID] = []
    for match in matches:
        try:
            chunk_ids.append(UUID(match.id))
        except ValueError:
            meta_id = (match.metadata or {}).get("chunk_id")
            if meta_id:
                try:
                    chunk_ids.append(UUID(str(meta_id)))
                except ValueError:
                    logger.warning("Invalid chunk id in metadata: %s", meta_id)
            else:
                logger.warning("Pinecone match id is not a valid UUID: %s", match.id)

    chunks = await _fetch_chunks(chunk_ids)

    if not chunks:
        answer = (
            "Based on the filings available in our database, I cannot find specific "
            "information about that. Try asking about a specific company or filing period."
        )
        result = {
            "answer": answer,
            "receipts": [],
            "chunks_retrieved": len(matches),
            "chunks_cited": 0,
            "ticker": ticker,
            "question": question,
            "source_types": resolved_sources,
            "from_cache": False,
        }
        return result

    user_message = _build_user_message(question, chunks)
    answer = await _call_claude(user_message)

    cited_ids = _parse_cited_chunk_ids(answer)
    receipts = await build_receipts(cited_ids, chunks, answer)

    result: dict[str, Any] = {
        "answer": answer,
        "receipts": receipts,
        "chunks_retrieved": len(matches),
        "chunks_cited": len(cited_ids),
        "ticker": ticker,
        "question": question,
        "source_types": resolved_sources,
        "from_cache": False,
    }

    await cache_response(question, question_vector, ticker_upper, result)

    return result
