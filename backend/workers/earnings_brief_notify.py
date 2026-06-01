"""Send pre-earnings brief push notifications 48 hours before earnings."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Holding, Portfolio
from backend.app.redis_client import REDIS_URL, get_redis
from backend.services.push_notifications import send_push_notification

logger = logging.getLogger(__name__)

PUSH_WINDOW_HOURS = (46, 50)


async def _holders_for_ticker(session, ticker: str) -> list:
    result = await session.execute(
        select(Holding, Portfolio.user_id)
        .join(Portfolio, Portfolio.id == Holding.portfolio_id)
        .where(Holding.ticker == ticker.upper())
    )
    return list({row[1] for row in result.all()})


async def send_earnings_brief_notifications() -> int:
    now = datetime.now(timezone.utc)
    window_start = now + timedelta(hours=PUSH_WINDOW_HOURS[0])
    window_end = now + timedelta(hours=PUSH_WINDOW_HOURS[1])
    sent = 0

    redis = get_redis()

    async with AsyncSessionLocal() as session:
        companies = await session.execute(
            select(Company).where(Company.expected_earnings_date.is_not(None))
        )
        for company in companies.scalars().all():
            ed = company.expected_earnings_date
            if ed.tzinfo is None:
                ed = ed.replace(tzinfo=timezone.utc)
            if not (window_start <= ed <= window_end):
                continue

            dedupe_key = f"earnings_brief_push:{company.ticker}:{ed.date().isoformat()}"
            if await redis.get(dedupe_key):
                continue

            user_ids = await _holders_for_ticker(session, company.ticker)
            if not user_ids:
                continue

            title = f"{company.ticker} Earnings in 48 Hours"
            body = "Your pre-earnings brief is ready. Tap to read."
            for user_id in user_ids:
                result = await send_push_notification(
                    user_id,
                    title,
                    body,
                    data={"ticker": company.ticker, "type": "earnings_brief"},
                )
                if result.get("sent", 0) > 0:
                    sent += 1

            await redis.set(dedupe_key, "1", ex=7 * 86400)
            logger.info("Earnings brief push queued for %s (%s holders)", company.ticker, len(user_ids))

    return sent


async def send_earnings_brief_notifications_job(ctx: dict[str, Any]) -> int:
    return await send_earnings_brief_notifications()


class EarningsBriefNotifySettings:
    """arq worker: python -m arq backend.workers.earnings_brief_notify.EarningsBriefNotifySettings"""

    functions = [send_earnings_brief_notifications_job]
    redis_settings = RedisSettings.from_dsn(REDIS_URL)
    on_startup = lambda ctx: engine  # noqa: E731
    cron_jobs = [
        cron(send_earnings_brief_notifications_job, hour={8, 20}, minute=0),
    ]
