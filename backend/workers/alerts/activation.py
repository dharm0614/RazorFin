"""72-hour subscriber activation sequence (scheduled pushes via arq)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from arq.connections import ArqRedis, RedisSettings, create_pool
from sqlalchemy import desc, select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Alert, Company, Holding
from backend.app.redis_client import ALERT_DELIVERY_QUEUE, REDIS_URL, get_redis
from backend.workers.alerts.push import send_alert_push

logger = logging.getLogger(__name__)

ACTIVATION_PREFIX = "activation"
STEP1_HOURS = 20
STEP2_HOURS = 38
STEP3_HOURS = 62
EARNINGS_WINDOW_DAYS = 30

_arq_pool: Optional[ArqRedis] = None


def _activation_key(user_id: UUID, step: int) -> str:
    return f"{ACTIVATION_PREFIX}:{user_id}:step{step}"


async def get_arq_pool() -> ArqRedis:
    global _arq_pool
    if _arq_pool is None:
        _arq_pool = await create_pool(RedisSettings.from_dsn(REDIS_URL))
    return _arq_pool


async def _portfolio_tickers(portfolio_id: UUID) -> list[str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Holding.ticker).where(Holding.portfolio_id == portfolio_id)
        )
        return [row[0] for row in result.all()]


async def _best_historical_alert(ticker: str) -> Optional[Alert]:
    """Most interesting material alert in the last 90 days for a ticker."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Alert)
            .where(
                Alert.ticker == ticker,
                Alert.summary.isnot(None),
            )
            .order_by(desc(Alert.delivered_at).nulls_last(), desc(Alert.id))
            .limit(20)
        )
        alerts = list(result.scalars().all())

    if not alerts:
        return None

    def sort_key(alert: Alert) -> tuple[int, float]:
        summary = (alert.summary or "").lower()
        high = any(
            kw in summary
            for kw in (
                "going concern",
                "legal proceeding",
                "material weakness",
                "impairment",
                "covenant",
            )
        )
        delivered = alert.delivered_at or datetime.min.replace(tzinfo=timezone.utc)
        return (0 if high else 1, -delivered.timestamp())

    return sorted(alerts, key=sort_key)[0]


async def _earnings_within_30_days(tickers: list[str]) -> Optional[tuple[str, int]]:
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(days=EARNINGS_WINDOW_DAYS)
    async with AsyncSessionLocal() as session:
        for ticker in tickers:
            company = await session.scalar(
                select(Company).where(Company.ticker == ticker)
            )
            if company and company.expected_earnings_date:
                ed = company.expected_earnings_date
                if ed.tzinfo is None:
                    ed = ed.replace(tzinfo=timezone.utc)
                if now <= ed <= horizon:
                    days = max(0, (ed - now).days)
                    return ticker, days
    return None


async def _store_activation_step(
    user_id: UUID,
    step: int,
    payload: dict[str, Any],
) -> None:
    redis = get_redis()
    await redis.set(_activation_key(user_id, step), json.dumps(payload))


async def _schedule_activation_job(
    user_id: UUID,
    step: int,
    defer: timedelta,
) -> datetime:
    fire_at = datetime.now(timezone.utc) + defer
    pool = await get_arq_pool()
    await pool.enqueue_job(
        "deliver_activation_push",
        str(user_id),
        step,
        _defer_by=defer,
        _queue_name=ALERT_DELIVERY_QUEUE,
    )
    return fire_at


async def deliver_activation_push(ctx: dict[str, Any], user_id: str, step: int) -> None:
    """arq job: read activation payload from Redis and send push."""
    uid = UUID(user_id)
    redis = get_redis()
    raw = await redis.get(_activation_key(uid, step))
    if not raw:
        logger.warning("Activation step %s missing for user %s", step, user_id)
        return

    payload = json.loads(raw)
    alert_id = UUID(payload["alert_id"])
    await send_alert_push(
        user_id=uid,
        alert_id=alert_id,
        ticker=payload["ticker"],
        filing_type=payload.get("filing_type", "10-K"),
        summary=payload.get("summary", ""),
        title=payload.get("title"),
        body=payload.get("body"),
    )
    logger.info("Delivered activation step %s for user %s", step, user_id)


async def trigger_activation_sequence(user_id: UUID, portfolio_id: UUID) -> dict[str, Any]:
    """Schedule the 72-hour activation push sequence for a new subscriber."""
    tickers = await _portfolio_tickers(portfolio_id)
    result: dict[str, Any] = {
        "user_id": str(user_id),
        "portfolio_id": str(portfolio_id),
        "tickers": tickers,
        "scheduled": {},
    }

    if not tickers:
        logger.warning("Activation sequence skipped — portfolio %s has no holdings", portfolio_id)
        return result

    best_alert: Optional[Alert] = None
    for ticker in tickers:
        alert = await _best_historical_alert(ticker)
        if alert and (best_alert is None or (alert.delivered_at or datetime.min.replace(tzinfo=timezone.utc)) > (best_alert.delivered_at or datetime.min.replace(tzinfo=timezone.utc))):
            best_alert = alert

    if best_alert is None:
        logger.info(
            "Activation sequence for user %s — no historical alerts found in last 90 days",
            user_id,
        )
        result["skipped"] = True
        return result

    filing_type = "10-K"
    if best_alert.filing_id:
        async with AsyncSessionLocal() as session:
            from backend.app.models import Filing

            filing = await session.get(Filing, best_alert.filing_id)
            if filing and filing.filing_type:
                filing_type = filing.filing_type

    summary = best_alert.summary or ""
    preview = summary[:100] + ("…" if len(summary) > 100 else "")
    step1_title = f"{best_alert.ticker} {filing_type} We Found Something"
    step1_body = f"{preview} Tap to see what changed in this filing."

    step1_payload = {
        "alert_id": str(best_alert.id),
        "ticker": best_alert.ticker,
        "filing_type": filing_type,
        "summary": summary,
        "title": step1_title,
        "body": step1_body,
    }
    await _store_activation_step(user_id, 1, step1_payload)
    t1 = await _schedule_activation_job(user_id, 1, timedelta(hours=STEP1_HOURS))
    result["scheduled"]["step1"] = t1.isoformat()

    step2_payload = {
        "alert_id": str(best_alert.id),
        "ticker": best_alert.ticker,
        "filing_type": filing_type,
        "summary": summary,
        "title": "Ask Anything About This Filing",
        "body": "You received a filing alert. Tap to ask our AI what it means for your investment.",
    }
    await _store_activation_step(user_id, 2, step2_payload)
    t2 = await _schedule_activation_job(user_id, 2, timedelta(hours=STEP2_HOURS))
    result["scheduled"]["step2"] = t2.isoformat()

    earnings = await _earnings_within_30_days(tickers)
    if earnings:
        earn_ticker, days = earnings
        step3_payload = {
            "alert_id": str(best_alert.id),
            "ticker": earn_ticker,
            "filing_type": filing_type,
            "summary": summary,
            "title": f"{earn_ticker} Earnings in {days} Days",
            "body": "Your filing history suggests 3 things to watch. Tap for your pre-earnings brief.",
        }
        await _store_activation_step(user_id, 3, step3_payload)
        t3 = await _schedule_activation_job(user_id, 3, timedelta(hours=STEP3_HOURS))
        result["scheduled"]["step3"] = t3.isoformat()
    else:
        result["scheduled"]["step3"] = None

    logger.info(
        "Activation sequence scheduled for user %s — step1=%s step2=%s step3=%s",
        user_id,
        result["scheduled"].get("step1"),
        result["scheduled"].get("step2"),
        result["scheduled"].get("step3"),
    )
    return result


async def cancel_activation_sequence(user_id: UUID) -> int:
    """Remove all activation Redis keys for a user."""
    redis = get_redis()
    removed = 0
    for step in (1, 2, 3):
        key = _activation_key(user_id, step)
        if await redis.delete(key):
            removed += 1
    logger.info("Cancelled activation sequence for user %s (%s keys)", user_id, removed)
    return removed


class WorkerSettings:
    """arq worker: python -m arq backend.workers.alerts.activation.WorkerSettings"""

    functions = [deliver_activation_push]
    redis_settings = RedisSettings.from_dsn(REDIS_URL)
    queue_name = ALERT_DELIVERY_QUEUE
    max_jobs = 4
    job_timeout = 300
