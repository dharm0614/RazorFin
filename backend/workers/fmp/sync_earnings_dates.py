"""Weekly sync of companies.expected_earnings_date from FMP earnings calendar."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select, update

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company
from backend.app.redis_client import REDIS_URL
from backend.workers.fmp.client import FmpClient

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


async def sync_fmp_earnings_dates() -> int:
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
        if not symbol:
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

    logger.info("FMP earnings calendar sync updated %s companies", updated)
    return updated


async def sync_fmp_earnings_dates_job(ctx: dict) -> int:
    return await sync_fmp_earnings_dates()


class FmpEarningsSyncSettings:
    """arq worker: python -m arq backend.workers.fmp.sync_earnings_dates.FmpEarningsSyncSettings"""

    functions = [sync_fmp_earnings_dates_job]
    redis_settings = RedisSettings.from_dsn(REDIS_URL)
    on_startup = lambda ctx: engine  # noqa: E731
    cron_jobs = [
        cron(sync_fmp_earnings_dates_job, weekday=0, hour=6, minute=0),
    ]


if __name__ == "__main__":
    asyncio.run(sync_fmp_earnings_dates())
