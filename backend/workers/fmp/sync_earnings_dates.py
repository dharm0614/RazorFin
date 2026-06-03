"""Daily sync of next_earnings_date for active portfolio/watchlist companies via FMP."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, update

from backend.app.database import AsyncSessionLocal
from backend.app.models import Company
from backend.workers.fmp.client import FmpClient
from backend.workers.subscriber_tickers import get_active_subscriber_tickers

logger = logging.getLogger(__name__)


def _parse_earnings_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        if "T" in raw:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        else:
            dt = datetime.strptime(raw[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _next_upcoming_earnings(rows: list[dict], *, today: date) -> datetime | None:
    """Earliest earnings date on or after today from FMP /stable/earnings rows."""
    best: datetime | None = None
    today_str = today.isoformat()
    for row in rows:
        ed = _parse_earnings_date(str(row.get("date") or row.get("earningsDate") or ""))
        if not ed or ed.date().isoformat() < today_str:
            continue
        if best is None or ed < best:
            best = ed
    return best


async def sync_earnings_dates() -> int:
    """Update next_earnings_date for companies in active subscriber portfolios/watchlists."""
    active_tickers = sorted(set(await get_active_subscriber_tickers()))
    if not active_tickers:
        logger.info("Earnings sync: no active portfolio/watchlist tickers")
        return 0

    today = date.today()
    horizon = today + timedelta(days=120)
    by_ticker: dict[str, datetime] = {}

    async with FmpClient() as fmp:
        for ticker in active_tickers:
            rows = await fmp.earnings_for_symbol(ticker)
            ed = _next_upcoming_earnings(rows, today=today)
            if ed and ed.date() <= horizon:
                by_ticker[ticker] = ed

    updated = 0
    async with AsyncSessionLocal() as session:
        for ticker, earnings_date in by_ticker.items():
            company = await session.scalar(select(Company).where(Company.ticker == ticker))
            if not company:
                continue
            await session.execute(
                update(Company)
                .where(Company.id == company.id)
                .values(
                    expected_earnings_date=earnings_date,
                    next_earnings_date=earnings_date,
                )
            )
            updated += 1
        await session.commit()

    logger.info(
        "FMP earnings sync updated %s of %s active companies",
        updated,
        len(active_tickers),
    )
    return updated


# Backward-compatible alias
sync_fmp_earnings_dates = sync_earnings_dates


if __name__ == "__main__":
    asyncio.run(sync_earnings_dates())
