"""Load filing text chunks from Postgres with Pinecone fallback."""

from __future__ import annotations

import asyncio
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Chunk, Company, Filing
from backend.app.pinecone_client import VECTOR_DIMENSION, get_index
from backend.app.rag.highlight_span import display_chunk_span


async def _chunks_from_pinecone(filing_id: UUID, ticker: str) -> list[dict]:
    """Fetch chunk text from Pinecone metadata when DB rows are missing."""
    index = get_index()
    try:
        result = await asyncio.to_thread(
            index.query,
            vector=[0.0] * VECTOR_DIMENSION,
            top_k=50,
            include_metadata=True,
            filter={"filing_id": {"$eq": str(filing_id)}},
        )
    except Exception:
        try:
            result = await asyncio.to_thread(
                index.query,
                vector=[0.0] * VECTOR_DIMENSION,
                top_k=50,
                include_metadata=True,
                filter={"filing_id": str(filing_id), "ticker": {"$eq": ticker.upper()}},
            )
        except Exception:
            return []

    rows: list[dict] = []
    for match in result.matches or []:
        meta = match.metadata or {}
        text = meta.get("text") or meta.get("chunk_text") or meta.get("raw_text") or ""
        if not str(text).strip():
            continue
        rows.append(
            {
                "text": str(text),
                "section": meta.get("section_name") or meta.get("section") or "General",
                "index": int(meta.get("chunk_index") or len(rows)),
            }
        )
    rows.sort(key=lambda r: r["index"])
    return rows


async def load_filing_chunks(
    db: AsyncSession, filing_id: UUID
) -> tuple[Optional[Filing], list[Chunk], list[dict]]:
    """
    Returns (filing, db_chunks, pinecone_fallback_sections).
    pinecone_fallback is non-empty only when DB has no chunks.
    """
    filing = await db.scalar(select(Filing).where(Filing.id == filing_id))
    if filing is None:
        return None, [], []

    result = await db.execute(
        select(Chunk)
        .where(Chunk.filing_id == filing.id)
        .order_by(Chunk.chunk_index)
    )
    chunks = list(result.scalars().all())
    if chunks:
        return filing, chunks, []

    fallback = await _chunks_from_pinecone(filing.id, filing.ticker)
    return filing, [], fallback


async def filing_content_payload(
    db: AsyncSession, filing_id: UUID, highlight: Optional[str] = None
) -> dict:
    filing, chunks, fallback = await load_filing_chunks(db, filing_id)
    if filing is None:
        raise ValueError("Filing not found")

    company = await db.scalar(select(Company).where(Company.ticker == filing.ticker))
    company_name = company.company_name if company else filing.ticker

    if chunks:
        section_list = []
        for i, c in enumerate(chunks):
            text, char_start, char_end = display_chunk_span(
                c.raw_text, c.char_start, c.char_end
            )
            if not text:
                continue
            item = {
                "text": text,
                "section": c.section_name or "General",
                "index": c.chunk_index if c.chunk_index is not None else i,
            }
            if char_start is not None:
                item["char_start"] = char_start
                if char_end is not None:
                    item["char_end"] = char_end
            section_list.append(item)
        filing_text = "\n\n".join(s["text"] for s in section_list)
    elif fallback:
        section_list = fallback
        filing_text = "\n\n".join(s["text"] for s in section_list)
    else:
        section_list = []
        filing_text = ""

    highlight_section: Optional[str] = None
    if highlight:
        needle = highlight.strip().lower().replace("_", " ")
        for s in section_list:
            if needle and needle[:30] in s["section"].lower().replace("_", " "):
                highlight_section = s["section"]
                break
            if needle and needle[:40] in s["text"].lower():
                highlight_section = s["section"]
                break

    return {
        "filing_id": str(filing.id),
        "ticker": filing.ticker,
        "company_name": company_name,
        "filing_type": filing.filing_type,
        "filed_at": filing.filed_at,
        "period_of_report": getattr(filing, "period_of_report", None),
        "filing_text": filing_text,
        "chunks": section_list,
        "highlight_section": highlight_section,
    }
