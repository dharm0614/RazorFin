"""Resolve citation IDs (chunk, filing, or transcript UUID) to loadable document sources."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Chunk, Filing, Transcript


@dataclass
class ResolvedCitation:
    """Where to load full document text for a [[CITE:id:section]] token."""

    source_type: str  # "filing" | "transcript"
    document_id: UUID
    ticker: str
    section_hint: Optional[str] = None
    chunk_id: Optional[UUID] = None


async def resolve_citation_id(
    db: AsyncSession, cite_id: UUID, section_hint: Optional[str] = None
) -> ResolvedCitation:
    """
    Map any cited UUID to a filing or transcript document id.

    Order: chunk row → filing row → transcript row → chunk rows owned by filing/transcript id.
    """
    chunk = await db.scalar(select(Chunk).where(Chunk.id == cite_id))
    if chunk is not None:
        if chunk.transcript_id:
            return ResolvedCitation(
                source_type="transcript",
                document_id=chunk.transcript_id,
                ticker=(chunk.ticker or "").upper(),
                section_hint=section_hint or chunk.section_name,
                chunk_id=chunk.id,
            )
        if chunk.filing_id:
            return ResolvedCitation(
                source_type="filing",
                document_id=chunk.filing_id,
                ticker=(chunk.ticker or "").upper(),
                section_hint=section_hint or chunk.section_name,
                chunk_id=chunk.id,
            )

    filing = await db.scalar(select(Filing).where(Filing.id == cite_id))
    if filing is not None:
        return ResolvedCitation(
            source_type="filing",
            document_id=filing.id,
            ticker=filing.ticker.upper(),
            section_hint=section_hint,
        )

    transcript = await db.scalar(select(Transcript).where(Transcript.id == cite_id))
    if transcript is not None:
        return ResolvedCitation(
            source_type="transcript",
            document_id=transcript.id,
            ticker=transcript.ticker.upper(),
            section_hint=section_hint,
        )

    # CITE id may be filing_id / transcript_id with no direct row match on that UUID as PK
    result = await db.execute(
        select(Chunk)
        .where(Chunk.filing_id == cite_id)
        .order_by(Chunk.chunk_index)
        .limit(1)
    )
    chunk = result.scalars().first()
    if chunk is not None:
        return ResolvedCitation(
            source_type="filing",
            document_id=cite_id,
            ticker=(chunk.ticker or "").upper(),
            section_hint=section_hint or chunk.section_name,
            chunk_id=chunk.id,
        )

    result = await db.execute(
        select(Chunk)
        .where(Chunk.transcript_id == cite_id)
        .order_by(Chunk.chunk_index)
        .limit(1)
    )
    chunk = result.scalars().first()
    if chunk is not None:
        return ResolvedCitation(
            source_type="transcript",
            document_id=cite_id,
            ticker=(chunk.ticker or "").upper(),
            section_hint=section_hint or chunk.section_name,
            chunk_id=chunk.id,
        )

    raise ValueError("Citation source not found")
