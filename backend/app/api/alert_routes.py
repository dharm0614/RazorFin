"""Alert listing and detail API routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.bigquery_client import log_alert_interaction
from backend.app.database import get_db
from backend.app.filing_diff import word_level_diff
from backend.app.models import Alert, Chunk, Company, Filing, User
from backend.app.rag.receipts import build_receipts

router = APIRouter(tags=["alerts"])


class AlertListItem(BaseModel):
    id: UUID
    ticker: Optional[str]
    filing_type: Optional[str]
    alert_type: Optional[str]
    summary: Optional[str]
    delivered_at: Optional[datetime]
    opened_at: Optional[datetime]
    is_read: bool


class AlertListResponse(BaseModel):
    items: list[AlertListItem]
    page: int
    page_size: int
    total: int


class ReceiptItem(BaseModel):
    chunk_id: str
    section_name: str
    page_number: int
    chunk_raw_text: str
    sentence_text: str
    sentence_char_start: int
    sentence_char_end: int
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    filing_id: Optional[str] = None
    transcript_id: Optional[str] = None
    ticker: Optional[str] = None
    source_type: Optional[str] = None


class AlertDetailResponse(BaseModel):
    id: UUID
    ticker: Optional[str]
    company_name: Optional[str] = None
    filing_type: Optional[str]
    section_name: Optional[str] = None
    alert_type: Optional[str]
    summary: Optional[str]
    change_summary: Optional[str] = None
    old_text: Optional[str]
    new_text: Optional[str]
    filed_at: Optional[datetime] = None
    delivered_at: Optional[datetime]
    opened_at: Optional[datetime]
    receipts: list[ReceiptItem]
    filing_id: Optional[str] = None
    diff_ops: list[dict[str, str]] = []


def _truncate_summary(summary: Optional[str], limit: int = 150) -> Optional[str]:
    if not summary:
        return summary
    if len(summary) <= limit:
        return summary
    return summary[: limit - 3] + "..."


async def _days_before_earnings(
    db: AsyncSession, ticker: Optional[str], filing_id: Optional[UUID]
) -> Optional[int]:
    if not ticker:
        return None
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    if not company or not company.expected_earnings_date:
        return None

    now = datetime.now(timezone.utc)
    earnings = company.expected_earnings_date
    if earnings.tzinfo is None:
        earnings = earnings.replace(tzinfo=timezone.utc)

    if filing_id:
        filing = await db.get(Filing, filing_id)
        if filing and filing.filed_at:
            filed = filing.filed_at
            if filed.tzinfo is None:
                filed = filed.replace(tzinfo=timezone.utc)
            return max(0, (earnings - filed).days)
    return max(0, (earnings - now).days)


@router.get("", response_model=AlertListResponse)
async def list_alerts(
    page: int = 1,
    page_size: int = 20,
    material_only: bool = Query(False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertListResponse:
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    offset = (page - 1) * page_size

    filters = [Alert.user_id == user.id]
    if material_only:
        filters.append(Alert.material_changes_detected.is_(True))

    total = await db.scalar(
        select(func.count()).select_from(Alert).where(*filters)
    )
    result = await db.execute(
        select(Alert)
        .where(*filters)
        .order_by(desc(Alert.delivered_at).nulls_last(), desc(Alert.id))
        .offset(offset)
        .limit(page_size)
    )
    alerts = result.scalars().all()

    filing_types: dict[UUID, str] = {}
    filing_ids = [a.filing_id for a in alerts if a.filing_id]
    if filing_ids:
        filings = await db.execute(
            select(Filing.id, Filing.filing_type).where(Filing.id.in_(filing_ids))
        )
        filing_types = {row[0]: row[1] for row in filings.all()}

    items = [
        AlertListItem(
            id=a.id,
            ticker=a.ticker,
            filing_type=filing_types.get(a.filing_id) if a.filing_id else None,
            alert_type=a.alert_type,
            summary=_truncate_summary(a.summary),
            delivered_at=a.delivered_at,
            opened_at=a.opened_at,
            is_read=(a.read_status or "unread") == "read",
        )
        for a in alerts
    ]
    return AlertListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=int(total or 0),
    )


@router.get("/{alert_id}", response_model=AlertDetailResponse)
async def get_alert(
    alert_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    alert = await db.scalar(
        select(Alert).where(Alert.id == alert_id, Alert.user_id == user.id)
    )
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")

    now = datetime.now(timezone.utc)
    if (alert.read_status or "unread") != "read":
        alert.read_status = "read"
    if alert.opened_at is None:
        alert.opened_at = now
    await db.commit()

    filing_type: Optional[str] = None
    filed_at: Optional[datetime] = None
    company_name: Optional[str] = None
    if alert.filing_id:
        filing = await db.get(Filing, alert.filing_id)
        if filing:
            filing_type = filing.filing_type
            filed_at = filing.filed_at

    if alert.ticker:
        company = await db.scalar(
            select(Company).where(Company.ticker == alert.ticker.upper())
        )
        if company:
            company_name = company.company_name

    section_name: Optional[str] = None
    if isinstance(alert.chunk_ids, dict):
        section_name = alert.chunk_ids.get("section_name")

    receipts: list[ReceiptItem] = []
    chunk_ids: list[UUID] = []
    if alert.chunk_ids:
        raw_ids = (
            alert.chunk_ids.get("cited")
            or alert.chunk_ids.get("chunk_ids")
            or alert.chunk_ids.get("ids")
            or []
        )
        if isinstance(alert.chunk_ids, list):
            raw_ids = alert.chunk_ids
        for item in raw_ids:
            try:
                chunk_ids.append(UUID(str(item)))
            except ValueError:
                continue

    if chunk_ids:
        chunks_result = await db.execute(
            select(Chunk).where(Chunk.id.in_(chunk_ids))
        )
        chunks = list(chunks_result.scalars().all())
        built = await build_receipts(chunk_ids, chunks, alert.summary or "", db=db)
        receipts = [ReceiptItem(**r) for r in built]

    diff_ops = word_level_diff(alert.old_text or "", alert.new_text or "")

    if not section_name and receipts:
        section_name = receipts[0].section_name

    return AlertDetailResponse(
        id=alert.id,
        ticker=alert.ticker,
        company_name=company_name,
        filing_type=filing_type,
        section_name=section_name,
        alert_type=alert.alert_type,
        summary=alert.summary,
        change_summary=alert.change_summary,
        old_text=alert.old_text,
        new_text=alert.new_text,
        filed_at=filed_at,
        delivered_at=alert.delivered_at,
        opened_at=alert.opened_at,
        receipts=receipts,
        filing_id=str(alert.filing_id) if alert.filing_id else None,
        diff_ops=diff_ops,
    )


@router.post("/{alert_id}/open")
async def open_alert(
    alert_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    alert = await db.scalar(
        select(Alert).where(Alert.id == alert_id, Alert.user_id == user.id)
    )
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")

    now = datetime.now(timezone.utc)
    alert.read_status = "read"
    if alert.opened_at is None:
        alert.opened_at = now

    days_before = await _days_before_earnings(db, alert.ticker, alert.filing_id)
    await db.commit()

    log_alert_interaction(
        user_id=user.id,
        alert_id=alert.id,
        action="opened",
        timestamp=now,
        ticker=alert.ticker,
        days_before_earnings=days_before,
    )

    return {"status": "success"}
