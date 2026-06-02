"""Subscriber notes and personal archive."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.models import Alert, Filing, Note, User, Watchlist
from backend.app.models import Holding, Portfolio
from backend.app.since_added import get_monitoring_date_added

router = APIRouter(tags=["notes"])


class NoteUpsertRequest(BaseModel):
    note_text: str = Field(min_length=1, max_length=5000)
    alert_id: Optional[str] = None
    filing_id: Optional[str] = None
    ticker: str = Field(min_length=1, max_length=20)


class NoteResponse(BaseModel):
    id: str
    alert_id: Optional[str]
    filing_id: Optional[str]
    ticker: str
    note_text: str
    created_at: datetime
    updated_at: datetime


class ArchiveEvent(BaseModel):
    alert_id: Optional[str]
    filing_id: Optional[str]
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    summary: Optional[str]
    note: Optional[NoteResponse]


class ArchiveCompany(BaseModel):
    ticker: str
    company_name: Optional[str]
    date_added: datetime
    events: list[ArchiveEvent]


class ArchiveSummary(BaseModel):
    companies_monitored: int
    monitoring_since: datetime
    notes_count: int
    archive_months: int
    companies: list[ArchiveCompany]


@router.get("/by-target", response_model=Optional[NoteResponse])
async def get_note_for_target(
    alert_id: Optional[str] = Query(None),
    filing_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Optional[NoteResponse]:
    query = select(Note).where(Note.user_id == user.id)
    if alert_id:
        try:
            query = query.where(Note.alert_id == UUID(alert_id))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid alert_id") from exc
    elif filing_id:
        try:
            query = query.where(Note.filing_id == UUID(filing_id))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid filing_id") from exc
    else:
        raise HTTPException(status_code=400, detail="alert_id or filing_id required")

    row = await db.scalar(query.order_by(desc(Note.updated_at)).limit(1))
    if not row:
        return None
    return NoteResponse(
        id=str(row.id),
        alert_id=str(row.alert_id) if row.alert_id else None,
        filing_id=str(row.filing_id) if row.filing_id else None,
        ticker=row.ticker,
        note_text=row.note_text,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.post("", response_model=NoteResponse)
async def save_note(
    body: NoteUpsertRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    ticker = body.ticker.strip().upper()
    alert_uuid = filing_uuid = None
    if body.alert_id:
        try:
            alert_uuid = UUID(body.alert_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid alert_id") from exc
    if body.filing_id:
        try:
            filing_uuid = UUID(body.filing_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid filing_id") from exc

    existing_query = select(Note).where(Note.user_id == user.id)
    if alert_uuid:
        existing_query = existing_query.where(Note.alert_id == alert_uuid)
    elif filing_uuid:
        existing_query = existing_query.where(Note.filing_id == filing_uuid)
    else:
        raise HTTPException(status_code=400, detail="alert_id or filing_id required")

    row = await db.scalar(existing_query.limit(1))
    now = datetime.now(timezone.utc)
    if row:
        row.note_text = body.note_text.strip()
        row.updated_at = now
    else:
        row = Note(
            user_id=user.id,
            alert_id=alert_uuid,
            filing_id=filing_uuid,
            ticker=ticker,
            note_text=body.note_text.strip(),
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    await db.commit()
    await db.refresh(row)
    return NoteResponse(
        id=str(row.id),
        alert_id=str(row.alert_id) if row.alert_id else None,
        filing_id=str(row.filing_id) if row.filing_id else None,
        ticker=row.ticker,
        note_text=row.note_text,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("/archive", response_model=ArchiveSummary)
async def personal_archive(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ArchiveSummary:
    portfolio_tickers = await db.execute(
        select(Holding.ticker)
        .join(Portfolio, Holding.portfolio_id == Portfolio.id)
        .where(Portfolio.user_id == user.id)
    )
    watchlist_tickers = await db.execute(
        select(Watchlist.ticker).where(Watchlist.user_id == user.id)
    )
    tickers = sorted(
        {row[0].upper() for row in portfolio_tickers.all()}
        | {row[0].upper() for row in watchlist_tickers.all()}
    )

    notes_result = await db.execute(
        select(Note).where(Note.user_id == user.id).order_by(desc(Note.updated_at))
    )
    all_notes = list(notes_result.scalars().all())
    notes_count = len(all_notes)

    monitoring_since = user.created_at
    if monitoring_since and monitoring_since.tzinfo is None:
        monitoring_since = monitoring_since.replace(tzinfo=timezone.utc)

    archive_months = max(
        1,
        int((datetime.now(timezone.utc) - monitoring_since).days / 30),
    ) if monitoring_since else 1

    notes_by_alert = {str(n.alert_id): n for n in all_notes if n.alert_id}
    notes_by_filing = {str(n.filing_id): n for n in all_notes if n.filing_id}

    companies: list[ArchiveCompany] = []
    for ticker in tickers:
        date_added = await get_monitoring_date_added(db, user.id, ticker)
        alerts_result = await db.execute(
            select(Alert, Filing.filing_type, Filing.filed_at)
            .outerjoin(Filing, Alert.filing_id == Filing.id)
            .where(
                Alert.user_id == user.id,
                func.upper(Alert.ticker) == ticker,
                Alert.material_changes_detected.is_(True),
            )
            .order_by(desc(Alert.delivered_at).nulls_last())
        )
        events: list[ArchiveEvent] = []
        for alert, filing_type, filed_at in alerts_result.all():
            note = notes_by_alert.get(str(alert.id))
            events.append(
                ArchiveEvent(
                    alert_id=str(alert.id),
                    filing_id=str(alert.filing_id) if alert.filing_id else None,
                    filing_type=filing_type,
                    filed_at=filed_at or alert.delivered_at,
                    summary=alert.change_summary or alert.summary,
                    note=(
                        NoteResponse(
                            id=str(note.id),
                            alert_id=str(note.alert_id) if note.alert_id else None,
                            filing_id=str(note.filing_id) if note.filing_id else None,
                            ticker=note.ticker,
                            note_text=note.note_text,
                            created_at=note.created_at,
                            updated_at=note.updated_at,
                        )
                        if note
                        else None
                    ),
                )
            )

        for note in all_notes:
            if note.ticker.upper() != ticker or note.alert_id:
                continue
            if note.filing_id and str(note.filing_id) in notes_by_filing:
                filing = await db.get(Filing, note.filing_id)
                events.append(
                    ArchiveEvent(
                        alert_id=None,
                        filing_id=str(note.filing_id),
                        filing_type=filing.filing_type if filing else None,
                        filed_at=filing.filed_at if filing else note.created_at,
                        summary="Personal note on filing",
                        note=NoteResponse(
                            id=str(note.id),
                            alert_id=None,
                            filing_id=str(note.filing_id),
                            ticker=note.ticker,
                            note_text=note.note_text,
                            created_at=note.created_at,
                            updated_at=note.updated_at,
                        ),
                    )
                )

        events.sort(key=lambda e: e.filed_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        companies.append(
            ArchiveCompany(
                ticker=ticker,
                company_name=None,
                date_added=date_added,
                events=events,
            )
        )

    return ArchiveSummary(
        companies_monitored=len(tickers),
        monitoring_since=monitoring_since or datetime.now(timezone.utc),
        notes_count=notes_count,
        archive_months=archive_months,
        companies=companies,
    )
