"""Filing diff and content API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.citation_resolve import resolve_citation_id
from backend.app.filing_content import filing_content_payload
from backend.app.filing_diff import word_level_diff
from backend.app.models import Chunk, Filing, User
from backend.app.transcript_content import transcript_content_payload

router = APIRouter(tags=["filings"])


class DiffOperation(BaseModel):
    type: str
    text: str


class FilingDiffResponse(BaseModel):
    current_filing_id: str
    previous_filing_id: str
    operations: list[DiffOperation]


class FilingContentChunk(BaseModel):
    text: str
    section: str
    index: int


class FilingContentResponse(BaseModel):
    filing_id: str
    ticker: str
    company_name: Optional[str]
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    period_of_report: Optional[str] = None
    filing_text: str
    chunks: list[FilingContentChunk]
    highlight_section: Optional[str] = None


class TranscriptContentChunk(BaseModel):
    text: str
    section: str
    index: int
    speaker_name: Optional[str] = None


class CitationSourceResponse(BaseModel):
    source_type: str
    document_id: str
    ticker: str
    section_hint: Optional[str] = None


class TranscriptContentResponse(BaseModel):
    transcript_id: str
    ticker: str
    company_name: Optional[str]
    earnings_date: Optional[datetime]
    fiscal_quarter: Optional[str] = None
    fiscal_year: Optional[int] = None
    call_type: Optional[str] = None
    body_text: str
    prepared_remarks: str
    qa_section: str
    chunks: list[TranscriptContentChunk]
    highlight_section: Optional[str] = None


@router.get("/citations/{cite_id}/resolve", response_model=CitationSourceResponse)
async def resolve_citation(
    cite_id: str,
    section: Optional[str] = Query(None, max_length=200),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CitationSourceResponse:
    """Resolve chunk/filing/transcript UUID from a chat citation to a loadable document."""
    _ = user
    try:
        cite_uuid = UUID(cite_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid citation id",
        ) from exc

    try:
        resolved = await resolve_citation_id(db, cite_uuid, section_hint=section)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citation source not found",
        ) from exc

    return CitationSourceResponse(
        source_type=resolved.source_type,
        document_id=str(resolved.document_id),
        ticker=resolved.ticker,
        section_hint=resolved.section_hint,
    )


@router.get("/citations/{cite_id}/content")
async def get_citation_content(
    cite_id: str,
    section: Optional[str] = Query(None, max_length=500),
    highlight: Optional[str] = Query(None, max_length=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Load filing or transcript content for any citation id (chunk, filing, or transcript UUID).
    """
    _ = user
    try:
        cite_uuid = UUID(cite_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid citation id",
        ) from exc

    hint = highlight or section
    try:
        resolved = await resolve_citation_id(db, cite_uuid, section_hint=section)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citation source not found",
        ) from exc

    if resolved.source_type == "transcript":
        try:
            payload = await transcript_content_payload(
                db, resolved.document_id, highlight=hint
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Transcript not found",
            ) from exc
        if not payload["body_text"] and not payload["chunks"]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No transcript content available",
            )
        return TranscriptContentResponse(
            transcript_id=payload["transcript_id"],
            ticker=payload["ticker"],
            company_name=payload["company_name"],
            earnings_date=payload["earnings_date"],
            fiscal_quarter=payload.get("fiscal_quarter"),
            fiscal_year=payload.get("fiscal_year"),
            call_type=payload.get("call_type"),
            body_text=payload["body_text"],
            prepared_remarks=payload["prepared_remarks"],
            qa_section=payload["qa_section"],
            chunks=[TranscriptContentChunk(**c) for c in payload["chunks"]],
            highlight_section=payload.get("highlight_section"),
        )

    try:
        payload = await filing_content_payload(db, resolved.document_id, highlight=hint)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Filing not found",
        ) from exc
    if not payload["filing_text"] and not payload["chunks"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No filing content available",
        )
    return FilingContentResponse(
        filing_id=payload["filing_id"],
        ticker=payload["ticker"],
        company_name=payload["company_name"],
        filing_type=payload["filing_type"],
        filed_at=payload["filed_at"],
        period_of_report=payload.get("period_of_report"),
        filing_text=payload["filing_text"],
        chunks=[FilingContentChunk(**c) for c in payload["chunks"]],
        highlight_section=payload.get("highlight_section"),
    )


@router.get("/transcripts/{transcript_id}/content", response_model=TranscriptContentResponse)
async def get_transcript_content(
    transcript_id: str,
    highlight: Optional[str] = Query(None, max_length=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TranscriptContentResponse:
    _ = user
    try:
        transcript_uuid = UUID(transcript_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid transcript id",
        ) from exc

    try:
        payload = await transcript_content_payload(db, transcript_uuid, highlight=highlight)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript not found",
        ) from exc

    if not payload["body_text"] and not payload["chunks"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No transcript content available",
        )

    return TranscriptContentResponse(
        transcript_id=payload["transcript_id"],
        ticker=payload["ticker"],
        company_name=payload["company_name"],
        earnings_date=payload["earnings_date"],
        fiscal_quarter=payload.get("fiscal_quarter"),
        fiscal_year=payload.get("fiscal_year"),
        call_type=payload.get("call_type"),
        body_text=payload["body_text"],
        prepared_remarks=payload["prepared_remarks"],
        qa_section=payload["qa_section"],
        chunks=[TranscriptContentChunk(**c) for c in payload["chunks"]],
        highlight_section=payload.get("highlight_section"),
    )


@router.get("/{filing_id}/content", response_model=FilingContentResponse)
async def get_filing_content(
    filing_id: str,
    highlight: Optional[str] = Query(None, max_length=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FilingContentResponse:
    _ = user
    try:
        filing_uuid = UUID(filing_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filing id",
        ) from exc

    try:
        payload = await filing_content_payload(db, filing_uuid, highlight=highlight)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Filing not found",
        ) from exc

    if not payload["filing_text"] and not payload["chunks"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No filing content available",
        )

    return FilingContentResponse(
        filing_id=payload["filing_id"],
        ticker=payload["ticker"],
        company_name=payload["company_name"],
        filing_type=payload["filing_type"],
        filed_at=payload["filed_at"],
        period_of_report=payload.get("period_of_report"),
        filing_text=payload["filing_text"],
        chunks=[FilingContentChunk(**c) for c in payload["chunks"]],
        highlight_section=payload.get("highlight_section"),
    )


async def _filing_section_text(db: AsyncSession, filing_id: UUID) -> str:
    result = await db.execute(
        select(Chunk)
        .where(Chunk.filing_id == filing_id)
        .order_by(Chunk.chunk_index)
    )
    parts = [(c.raw_text or "").strip() for c in result.scalars().all() if c.raw_text]
    return "\n\n".join(parts)


@router.get("/diff", response_model=FilingDiffResponse)
async def filing_diff(
    current_filing_id: UUID = Query(...),
    previous_filing_id: UUID = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FilingDiffResponse:
    _ = user
    current = await db.get(Filing, current_filing_id)
    previous = await db.get(Filing, previous_filing_id)
    if not current or not previous:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Filing not found",
        )

    old_text = await _filing_section_text(db, previous_filing_id)
    new_text = await _filing_section_text(db, current_filing_id)
    ops = word_level_diff(old_text, new_text)

    return FilingDiffResponse(
        current_filing_id=str(current_filing_id),
        previous_filing_id=str(previous_filing_id),
        operations=[DiffOperation(type=o["type"], text=o["text"]) for o in ops],
    )
