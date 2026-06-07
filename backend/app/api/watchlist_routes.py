"""Watchlist API — bookmark companies for filing monitoring without portfolio position."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.filing_activity import (
    _is_unread_alert,
    alerts_for_filings,
    latest_filings_by_ticker,
)
from backend.app.models import Alert, Company, User, Watchlist
from backend.workers.polling.on_demand_fetch import trigger_on_demand_fetch

router = APIRouter(tags=["watchlist"])


class WatchlistToggleRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)


class WatchlistItemResponse(BaseModel):
    ticker: str
    company_name: Optional[str]
    added_at: datetime
    last_filing_date: Optional[datetime]
    last_filing_type: Optional[str]
    material_changes_detected: bool
    unread_changes: bool
    latest_filing_alert_id: Optional[str]
    latest_filing_id: Optional[str]
    change_summary: Optional[str] = None
    build_status: Optional[str]
    data_status: Optional[str]


class WatchlistStatusResponse(BaseModel):
    ticker: str
    on_watchlist: bool


@router.get("", response_model=list[WatchlistItemResponse])
async def list_watchlist(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WatchlistItemResponse]:
    result = await db.execute(
        select(Watchlist)
        .where(Watchlist.user_id == user.id)
        .order_by(Watchlist.added_at.desc())
    )
    rows = list(result.scalars().all())
    if not rows:
        return []

    tickers = [r.ticker.upper() for r in rows]
    companies_result = await db.execute(
        select(Company).where(func.upper(Company.ticker).in_(tickers))
    )
    companies = {c.ticker.upper(): c for c in companies_result.scalars().all()}
    latest_filings = await latest_filings_by_ticker(db, tickers)
    filing_ids = [f.id for f in latest_filings.values()]
    alert_map = await alerts_for_filings(db, user.id, filing_ids)

    responses: list[WatchlistItemResponse] = []
    for row in rows:
        ticker = row.ticker.upper()
        company = companies.get(ticker)
        latest = latest_filings.get(ticker)
        alert = alert_map.get(latest.id) if latest else None
        has_changes = alert is not None
        responses.append(
            WatchlistItemResponse(
                ticker=row.ticker,
                company_name=company.company_name if company else row.ticker,
                added_at=row.added_at,
                last_filing_date=latest.filed_at if latest else None,
                last_filing_type=latest.filing_type if latest else None,
                material_changes_detected=has_changes,
                unread_changes=has_changes and _is_unread_alert(alert),
                latest_filing_alert_id=str(alert.id) if alert else None,
                latest_filing_id=str(latest.id) if latest else None,
                change_summary=(
                    (alert.change_summary or alert.summary) if alert else None
                ),
                build_status=company.build_status if company else None,
                data_status=company.data_status if company else None,
            )
        )
    return responses


@router.get("/{ticker}/status", response_model=WatchlistStatusResponse)
async def watchlist_status(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistStatusResponse:
    normalized = ticker.strip().upper()
    row = await db.scalar(
        select(Watchlist).where(
            Watchlist.user_id == user.id,
            func.upper(Watchlist.ticker) == normalized,
        )
    )
    return WatchlistStatusResponse(ticker=normalized, on_watchlist=row is not None)


@router.post("", response_model=WatchlistStatusResponse)
async def add_to_watchlist(
    body: WatchlistToggleRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistStatusResponse:
    ticker = body.ticker.strip().upper()
    if not ticker:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ticker required")

    company = await db.scalar(
        select(Company).where(func.upper(Company.ticker) == ticker)
    )
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {ticker} not found",
        )

    existing = await db.scalar(
        select(Watchlist).where(
            Watchlist.user_id == user.id,
            func.upper(Watchlist.ticker) == ticker,
        )
    )
    if existing:
        return WatchlistStatusResponse(ticker=ticker, on_watchlist=True)

    db.add(
        Watchlist(
            user_id=user.id,
            ticker=ticker,
            added_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()
    await trigger_on_demand_fetch([ticker], user.id)
    return WatchlistStatusResponse(ticker=ticker, on_watchlist=True)


@router.delete("/{ticker}", response_model=WatchlistStatusResponse)
async def remove_from_watchlist(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistStatusResponse:
    normalized = ticker.strip().upper()
    row = await db.scalar(
        select(Watchlist).where(
            Watchlist.user_id == user.id,
            func.upper(Watchlist.ticker) == normalized,
        )
    )
    if row:
        await db.delete(row)
        await db.commit()
    return WatchlistStatusResponse(ticker=normalized, on_watchlist=False)
