"""Core RAG pipeline: embed, retrieve, generate, cite, and build receipts."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any, Optional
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
# Override via ANTHROPIC_MODEL in .env if your API key does not have this snapshot.
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
TOP_K = 8
MAX_TOKENS = 1000

_CITE_PATTERN = re.compile(
    r"\[CITE:([0-9a-fA-F\-]{36})\]|CITE:([0-9a-fA-F\-]{36})",
)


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


def _build_user_message(question: str, chunks: list[Chunk]) -> str:
    parts = [
        "Answer the subscriber's question using only the filing passages below.",
        "",
        f"QUESTION: {question}",
        "",
        "FILING PASSAGES:",
    ]
    for chunk in chunks:
        parts.append(
            f"\nCHUNK [{chunk.id}] | Section: {chunk.section_name or 'General'} | "
            f"Page: {chunk.page_number or 1}\n{chunk.raw_text or ''}"
        )
    return "\n".join(parts)


async def _query_pinecone(
    question_vector: list[float],
    ticker: str,
    filing_type: Optional[str],
) -> list[Any]:
    index = get_index()
    filters: dict[str, Any] = {"ticker": {"$eq": ticker}}
    if filing_type:
        filters["filing_type"] = {"$eq": filing_type}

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
    *,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Run the full RAG pipeline for a subscriber question against a ticker's filings.

    Steps: embed question → Pinecone top-8 → fetch chunks → Claude → citations → receipts.
    """
    _ = user_id  # reserved for per-user logging, rate limits, and audit trails

    question_vector = await embed_question(question)

    if use_cache:
        cached = await get_cached_response(question_vector, ticker)
        if cached is not None:
            return cached

    matches = await _query_pinecone(question_vector, ticker, filing_type)
    chunk_ids: list[UUID] = []
    for match in matches:
        try:
            chunk_ids.append(UUID(match.id))
        except ValueError:
            logger.warning("Pinecone match id is not a valid UUID: %s", match.id)

    chunks = await _fetch_chunks(chunk_ids)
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
        "from_cache": False,
    }

    await cache_response(question, question_vector, ticker, result)

    return result
