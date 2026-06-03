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


async def sync_earnings_dates() -> int:
    """Update next_earnings_date for companies in active subscriber portfolios/watchlists."""
    active_tickers = set(await get_active_subscriber_tickers())
    if not active_tickers:
        logger.info("Earnings sync: no active portfolio/watchlist tickers")
        return 0

    today = date.today()
    from_date = today.isoformat()
    to_date = (today + timedelta(days=120)).isoformat()

    async with FmpClient() as fmp:
        rows = await fmp.earnings_calendar(from_date, to_date)

    if not rows:
        logger.warning("FMP earnings calendar returned no rows")
        return 0

    by_ticker: dict[str, datetime] = {}
    for row in rows:
        symbol = str(row.get("symbol") or row.get("ticker") or "").upper()
        if not symbol or symbol not in active_tickers:
            continue
        ed = _parse_earnings_date(str(row.get("date") or row.get("earningsDate") or ""))
        if not ed:
            continue
        existing = by_ticker.get(symbol)
        if existing is None or ed < existing:
            by_ticker[symbol] = ed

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
        "FMP earnings calendar sync updated %s of %s active companies",
        updated,
        len(active_tickers),
    )
    return updated


# Backward-compatible alias
sync_fmp_earnings_dates = sync_earnings_dates


if __name__ == "__main__":
    asyncio.run(sync_earnings_dates())
