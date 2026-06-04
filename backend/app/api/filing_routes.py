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
from backend.app.filing_content import filing_content_payload
from backend.app.filing_diff import word_level_diff
from backend.app.models import Chunk, Filing, User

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
