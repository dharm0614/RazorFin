"""Since-you-added timeline helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models import Alert, Filing, Holding, Portfolio, Watchlist


async def get_holding_date_added(
    db: AsyncSession, user_id: UUID, ticker: str
) -> datetime:
    """Return when the user added this ticker to portfolio; fall back to watchlist or 90d."""
    return await get_monitoring_date_added(db, user_id, ticker)


async def get_monitoring_date_added(
    db: AsyncSession, user_id: UUID, ticker: str
) -> datetime:
    """Earliest portfolio or watchlist add date for this ticker."""
    fallback = datetime.now(timezone.utc) - timedelta(days=90)
    result = await db.execute(
        select(Holding.date_added, Holding.last_updated)
        .join(Portfolio, Holding.portfolio_id == Portfolio.id)
        .where(
            Portfolio.user_id == user_id,
            func.upper(Holding.ticker) == ticker.upper(),
        )
    )
    row = result.first()
    if row is not None:
        date_added, last_updated = row
        chosen = date_added or last_updated or fallback
        if chosen.tzinfo is None:
            return chosen.replace(tzinfo=timezone.utc)
        return chosen

    watchlist_row = await db.scalar(
        select(Watchlist.added_at).where(
            Watchlist.user_id == user_id,
            func.upper(Watchlist.ticker) == ticker.upper(),
        )
    )
    if watchlist_row:
        if watchlist_row.tzinfo is None:
            return watchlist_row.replace(tzinfo=timezone.utc)
        return watchlist_row
    return fallback


async def since_added_alerts(
    db: AsyncSession, user_id: UUID, ticker: str
) -> tuple[datetime, list[dict]]:
    """Material change alerts since the user added this ticker."""
    ticker = ticker.upper()
    date_added = await get_holding_date_added(db, user_id, ticker)

    result = await db.execute(
        select(Alert, Filing.filing_type, Filing.filed_at)
        .outerjoin(Filing, Alert.filing_id == Filing.id)
        .where(
            Alert.user_id == user_id,
            func.upper(Alert.ticker) == ticker,
            Alert.material_changes_detected.is_(True),
            Alert.delivered_at >= date_added,
        )
        .order_by(desc(Alert.delivered_at).nulls_last())
    )

    items: list[dict] = []
    for alert, filing_type, filed_at in result.all():
        summary = alert.change_summary or alert.summary
        if summary and len(summary) > 160:
            summary = summary[:157] + "..."
        items.append(
            {
                "alert_id": str(alert.id),
                "filing_id": str(alert.filing_id) if alert.filing_id else None,
                "filing_type": filing_type,
                "filed_at": filed_at or alert.delivered_at,
                "summary": summary,
            }
        )
    return date_added, items
