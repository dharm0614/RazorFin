"""Filing activity indicators from filings + alerts (no scoring)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Alert, Filing


@dataclass
class FilingActivitySnapshot:
    last_filing_date: Optional[datetime]
    last_filing_type: Optional[str]
    material_changes_detected: bool
    unread_changes: bool
    latest_filing_alert_id: Optional[str]
    latest_filing_id: Optional[str]


@dataclass
class FilingActivityRow:
    filing_id: str
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    material_changes_detected: bool
    unread_changes: bool
    alert_id: Optional[str]


def _is_unread_alert(alert: Optional[Alert]) -> bool:
    if alert is None:
        return False
    return (alert.read_status or "unread") == "unread"


async def _latest_complete_filing(
    session: AsyncSession, ticker: str
) -> Optional[Filing]:
    return await session.scalar(
        select(Filing)
        .where(
            Filing.ticker == ticker.upper(),
            Filing.processing_status == "complete",
        )
        .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
        .limit(1)
    )


async def _alert_for_filing(
    session: AsyncSession,
    user_id: UUID,
    filing_id: UUID,
) -> Optional[Alert]:
    return await session.scalar(
        select(Alert)
        .where(Alert.user_id == user_id, Alert.filing_id == filing_id)
        .order_by(desc(Alert.delivered_at).nulls_last(), desc(Alert.id))
        .limit(1)
    )


async def latest_filing_activity(
    session: AsyncSession,
    ticker: str,
    user_id: UUID,
) -> FilingActivitySnapshot:
    filing = await _latest_complete_filing(session, ticker)
    if filing is None:
        return FilingActivitySnapshot(
            last_filing_date=None,
            last_filing_type=None,
            material_changes_detected=False,
            unread_changes=False,
            latest_filing_alert_id=None,
            latest_filing_id=None,
        )

    alert = await _alert_for_filing(session, user_id, filing.id)
    has_changes = alert is not None
    return FilingActivitySnapshot(
        last_filing_date=filing.filed_at,
        last_filing_type=filing.filing_type,
        material_changes_detected=has_changes,
        unread_changes=has_changes and _is_unread_alert(alert),
        latest_filing_alert_id=str(alert.id) if alert else None,
        latest_filing_id=str(filing.id),
    )


async def recent_filing_activity_rows(
    session: AsyncSession,
    ticker: str,
    user_id: UUID,
    *,
    limit: int = 3,
) -> list[FilingActivityRow]:
    result = await session.execute(
        select(Filing)
        .where(
            Filing.ticker == ticker.upper(),
            Filing.processing_status == "complete",
        )
        .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
        .limit(limit)
    )
    filings = list(result.scalars().all())
    if not filings:
        return []

    filing_ids = [f.id for f in filings]
    alerts_result = await session.execute(
        select(Alert).where(
            Alert.user_id == user_id,
            Alert.filing_id.in_(filing_ids),
        )
    )
    alert_by_filing: dict[UUID, Alert] = {}
    for alert in alerts_result.scalars().all():
        if alert.filing_id and alert.filing_id not in alert_by_filing:
            alert_by_filing[alert.filing_id] = alert

    rows: list[FilingActivityRow] = []
    for filing in filings:
        alert = alert_by_filing.get(filing.id)
        has_changes = alert is not None
        rows.append(
            FilingActivityRow(
                filing_id=str(filing.id),
                filing_type=filing.filing_type,
                filed_at=filing.filed_at,
                material_changes_detected=has_changes,
                unread_changes=has_changes and _is_unread_alert(alert),
                alert_id=str(alert.id) if alert else None,
            )
        )
    return rows


async def latest_filings_by_ticker(
    session: AsyncSession,
    tickers: list[str],
) -> dict[str, Filing]:
    if not tickers:
        return {}
    upper = [t.upper() for t in tickers]
    result = await session.execute(
        select(Filing)
        .where(
            Filing.ticker.in_(upper),
            Filing.processing_status == "complete",
        )
        .order_by(Filing.ticker, desc(Filing.filed_at).nulls_last(), desc(Filing.id))
    )
    latest: dict[str, Filing] = {}
    for filing in result.scalars().all():
        if filing.ticker not in latest:
            latest[filing.ticker] = filing
    return latest


async def alerts_for_filings(
    session: AsyncSession,
    user_id: UUID,
    filing_ids: list[UUID],
) -> dict[UUID, Alert]:
    if not filing_ids:
        return {}
    result = await session.execute(
        select(Alert).where(
            Alert.user_id == user_id,
            Alert.filing_id.in_(filing_ids),
        )
    )
    by_filing: dict[UUID, Alert] = {}
    for alert in result.scalars().all():
        if alert.filing_id and alert.filing_id not in by_filing:
            by_filing[alert.filing_id] = alert
    return by_filing
