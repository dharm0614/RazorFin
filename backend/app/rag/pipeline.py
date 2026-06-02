"""Core RAG pipeline: embed, retrieve, generate, cite, and build receipts."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator, Optional, Sequence
from uuid import UUID

import anthropic
import numpy as np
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
TOP_K = 15
MIN_MATCH_SCORE = 0.20
MAX_TOKENS = 2000
PINECONE_FETCH_BATCH = 100
DB_CHUNK_ID_LIMIT = 8000

_CITE_PATTERN = re.compile(
    r"\[CITE:([0-9a-fA-F\-]{36})\]|CITE:([0-9a-fA-F\-]{36})",
)

DEFAULT_SOURCE_TYPES: tuple[str, ...] = ("filing", "transcript", "insider")

_EMPTY_ANSWER = (
    "I searched our database but couldn't find specific information about that for "
    "this company. This may mean the topic wasn't covered in recent filings or the "
    "company hasn't filed on this topic recently."
)


@dataclass
class _VectorMatch:
    id: str
    score: float
    metadata: dict[str, Any]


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


def _build_user_message(question: str, chunks: list[Chunk], ticker: str = "") -> str:
    from backend.app.rag.chat_messages import build_current_user_message

    return build_current_user_message(
        question=question,
        ticker=ticker or None,
        context_type=None,
        context_data=None,
        chunks=chunks,
    )


async def _get_db_chunk_ids(
    ticker: str,
    source_types: list[str],
    filing_id: Optional[str] = None,
) -> list[UUID]:
    ticker_upper = ticker.upper()
    async with AsyncSessionLocal() as session:
        stmt = select(Chunk.id).where(Chunk.ticker == ticker_upper)
        if source_types:
            stmt = stmt.where(Chunk.source_type.in_(source_types))
        if filing_id:
            try:
                fid = UUID(str(filing_id))
            except ValueError:
                return []
            stmt = stmt.where(Chunk.filing_id == fid)
        stmt = stmt.limit(DB_CHUNK_ID_LIMIT)
        result = await session.execute(stmt)
        return list(result.scalars().all())


async def _query_pinecone_db_scoped(
    question_vector: list[float],
    ticker: str,
    source_types: list[str],
    filing_id: Optional[str] = None,
) -> list[_VectorMatch]:
    """
    Rank vectors only for chunk IDs that exist in Postgres for this ticker.

    Global Pinecone semantic search can return vectors from a legacy ingest whose
    chunk rows are not in the app database; scoping to DB ids fixes empty retrieval.
    """
    chunk_ids = await _get_db_chunk_ids(ticker, source_types, filing_id=filing_id)
    if not chunk_ids:
        logger.warning(
            "No DB chunks for ticker=%s sources=%s filing_id=%s",
            ticker,
            source_types,
            filing_id,
        )
        return []

    index = get_index()
    query = np.asarray(question_vector, dtype=np.float32)
    norm = float(np.linalg.norm(query))
    if norm > 0:
        query = query / norm

    scored: list[tuple[float, str]] = []
    id_strs = [str(cid) for cid in chunk_ids]

    for offset in range(0, len(id_strs), PINECONE_FETCH_BATCH):
        batch = id_strs[offset : offset + PINECONE_FETCH_BATCH]
        fetched = await asyncio.to_thread(index.fetch, ids=batch)
        vectors = fetched.vectors or {}
        for vector_id, record in vectors.items():
            values = record.values
            if not values:
                continue
            vec = np.asarray(values, dtype=np.float32)
            vec_norm = float(np.linalg.norm(vec))
            if vec_norm <= 0:
                continue
            score = float(np.dot(query, vec / vec_norm))
            scored.append((score, vector_id))

    scored.sort(key=lambda item: item[0], reverse=True)
    filtered = [(score, vid) for score, vid in scored if score > MIN_MATCH_SCORE]
    top = filtered[:TOP_K]
    logger.info(
        "DB-scoped Pinecone for %s: %s DB chunks, %s embedded, top_k=%s",
        ticker.upper(),
        len(chunk_ids),
        len(scored),
        len(top),
    )
    return [_VectorMatch(id=vid, score=score, metadata={}) for score, vid in top]


async def _query_pinecone_global(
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
    matches = list(result.matches or [])
    return [m for m in matches if float(getattr(m, "score", 0) or 0) > MIN_MATCH_SCORE]


def _matches_to_chunk_ids(matches: Sequence[Any]) -> list[UUID]:
    chunk_ids: list[UUID] = []
    for match in matches:
        try:
            chunk_ids.append(UUID(match.id))
            continue
        except ValueError:
            pass
        meta = getattr(match, "metadata", None) or {}
        meta_id = meta.get("chunk_id")
        if meta_id:
            try:
                chunk_ids.append(UUID(str(meta_id)))
            except ValueError:
                logger.warning("Invalid chunk id in metadata: %s", meta_id)
        else:
            logger.warning("Pinecone match id is not a valid UUID: %s", match.id)
    return chunk_ids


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


async def _call_claude(
    user_message: str,
    *,
    system_prompt: Optional[str] = None,
    conversation_history: Optional[Sequence[dict[str, str]]] = None,
) -> str:
    parts: list[str] = []
    async for text in stream_claude(
        system_prompt or SYSTEM_PROMPT,
        user_message,
        conversation_history=conversation_history,
    ):
        parts.append(text)
    return "".join(parts)


def build_claude_messages(
    user_message: str,
    conversation_history: Optional[Sequence[dict[str, str]]] = None,
) -> list[dict[str, str]]:
    """Build Anthropic messages array with prior turns + current user content."""
    messages: list[dict[str, str]] = []
    if conversation_history:
        for turn in conversation_history:
            role = (turn.get("role") or "").strip().lower()
            content = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})
    return messages


async def stream_claude(
    system_prompt: str,
    user_message: str,
    conversation_history: Optional[Sequence[dict[str, str]]] = None,
) -> AsyncIterator[str]:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    messages = build_claude_messages(user_message, conversation_history)
    async with client.messages.stream(
        model=ANTHROPIC_MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=messages,
    ) as stream:
        async for text in stream.text_stream:
            if text:
                yield text


def _is_stale_cached_answer(answer: str) -> bool:
    lowered = answer.lower()
    return (
        "no passages were provided" in lowered
        or "share the specific sec" in lowered
        or "please share" in lowered
        or         "based on the filings available in our database, i cannot find" in lowered
        or "i searched our database but couldn't find" in lowered
        or "couldn't find specific information" in lowered
    )


async def retrieve_relevant_chunks(
    question_vector: list[float],
    ticker: str,
    filing_type: Optional[str] = None,
    filing_id: Optional[str] = None,
    source_types: Optional[Sequence[str]] = None,
) -> tuple[list[Chunk], int]:
    """DB-scoped Pinecone retrieval → chunk rows from Postgres."""
    resolved_sources = _normalize_source_types(source_types)
    if filing_id:
        resolved_sources = ["filing"]

    matches: list[Any] = await _query_pinecone_db_scoped(
        question_vector,
        ticker,
        resolved_sources,
        filing_id=filing_id,
    )

    if not matches and not filing_id:
        logger.warning(
            "DB-scoped search empty for %s — falling back to global Pinecone query",
            ticker.upper(),
        )
        matches = await _query_pinecone_global(
            question_vector,
            ticker,
            filing_type,
            resolved_sources,
            filing_id=filing_id,
        )

    chunk_ids = _matches_to_chunk_ids(matches)
    chunks = await _fetch_chunks(chunk_ids)
    return chunks, len(matches)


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

    Steps: embed → DB-scoped Pinecone top-8 → fetch chunks → Claude → citations.
    """
    _ = user_id
    resolved_sources = _normalize_source_types(source_types)
    if filing_id:
        resolved_sources = ["filing"]

    question_vector = await embed_question(question)
    ticker_upper = ticker.upper()

    if use_cache and not filing_id:
        try:
            cached = await get_cached_response(question_vector, ticker_upper)
            if cached is not None and not _is_stale_cached_answer(
                str(cached.get("answer", ""))
            ):
                return cached
        except Exception:
            logger.exception("RAG cache read failed for %s — continuing without cache", ticker_upper)

    chunks, match_count = await retrieve_relevant_chunks(
        question_vector,
        ticker_upper,
        filing_type=filing_type,
        filing_id=filing_id,
        source_types=resolved_sources,
    )
    matches_count = match_count

    if not chunks:
        logger.info(
            "RAG retrieval found %s Pinecone matches but 0 DB chunks for %s — "
            "answering from model knowledge",
            matches_count,
            ticker_upper,
        )

    user_message = _build_user_message(question, chunks, ticker=ticker_upper)
    answer = await _call_claude(user_message)

    cited_ids = _parse_cited_chunk_ids(answer)
    receipts = await build_receipts(cited_ids, chunks, answer)

    result: dict[str, Any] = {
        "answer": answer,
        "receipts": receipts,
        "chunks_retrieved": matches_count,
        "chunks_cited": len(cited_ids),
        "ticker": ticker,
        "question": question,
        "source_types": resolved_sources,
        "from_cache": False,
    }

    if use_cache and not filing_id:
        try:
            await cache_response(question, question_vector, ticker_upper, result)
        except Exception:
            logger.exception("RAG cache write failed for %s", ticker_upper)

    return result
