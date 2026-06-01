"""Filing diff API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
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
