"""
Earnings calendar sync and daily new-transcript checks (arq worker).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select, update

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Transcript
from backend.app.redis_client import REDIS_URL
from backend.workers.transcripts.processor import process_transcript
from backend.workers.transcripts.scraper import (
    REQUEST_DELAY_SEC,
    scrape_latest_transcript,
    scrape_transcript,
    _fetch_html,
)

logger = logging.getLogger(__name__)

YAHOO_QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


async def fetch_earnings_calendar(tickers: list[str] | None = None) -> int:
    """
    Pull upcoming earnings dates from Yahoo Finance and store on companies table.
    Returns number of companies updated.
    """
    async with AsyncSessionLocal() as session:
        if tickers:
            result = await session.execute(
                select(Company).where(Company.ticker.in_([t.upper() for t in tickers]))
            )
        else:
            result = await session.execute(
                select(Company).where(~Company.ticker.like("CIK%"))
            )
        companies = list(result.scalars().all())

    if not companies:
        return 0

    updated = 0
    batch_size = 50
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=30.0,
    ) as client:
        for i in range(0, len(companies), batch_size):
            batch = companies[i : i + batch_size]
            symbols = ",".join(c.ticker for c in batch)
            try:
                response = await client.get(
                    YAHOO_QUOTE_URL,
                    params={"symbols": symbols, "fields": "earningsTimestamp"},
                )
                response.raise_for_status()
                payload = response.json()
                quotes = (
                    payload.get("quoteResponse", {}).get("result", []) or []
                )
                by_symbol = {q.get("symbol", "").upper(): q for q in quotes}
            except Exception as exc:
                logger.error("Yahoo earnings fetch failed: %s", exc)
                continue

            async with AsyncSessionLocal() as session:
                for company in batch:
                    quote = by_symbol.get(company.ticker)
                    if not quote:
                        continue
                    ts = quote.get("earningsTimestamp")
                    if not ts:
                        continue
                    earnings_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                    await session.execute(
                        update(Company)
                        .where(Company.id == company.id)
                        .values(expected_earnings_date=earnings_dt)
                    )
                    updated += 1
                await session.commit()
            await asyncio.sleep(0.5)

    logger.info("Updated expected_earnings_date for %s companies", updated)
    return updated


async def check_for_new_transcripts(ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    For companies with earnings in the last 3 days, scrape latest Motley Fool transcript.
    """
    _ = ctx
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(days=3)
    summary: dict[str, Any] = {"checked": 0, "scraped": 0, "processed": 0, "errors": 0}

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company).where(
                Company.expected_earnings_date.is_not(None),
                Company.expected_earnings_date >= window_start,
                Company.expected_earnings_date <= now + timedelta(days=1),
            )
        )
        companies = list(result.scalars().all())

    summary["checked"] = len(companies)

    for company in companies:
        try:
            data = await scrape_latest_transcript(company.ticker)
            if not data:
                continue
            summary["scraped"] += 1

            async with AsyncSessionLocal() as session:
                transcript = await session.scalar(
                    select(Transcript)
                    .where(Transcript.source_url == data.source_url)
                    .order_by(Transcript.created_at.desc())
                )
            if not transcript:
                continue

            proc = await process_transcript(transcript.id, data=data)
            if proc.get("success"):
                summary["processed"] += 1
            await asyncio.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            summary["errors"] += 1
            logger.error("check_for_new_transcripts %s: %s", company.ticker, exc)

    logger.info("Daily transcript check complete: %s", summary)
    return summary


async def fetch_earnings_calendar_job(ctx: dict[str, Any]) -> int:
    """arq cron job wrapper for earnings calendar sync."""
    _ = ctx
    return await fetch_earnings_calendar()


class TranscriptWorkerSettings:
    """arq worker: python -m arq backend.workers.transcripts.earnings_calendar.TranscriptWorkerSettings"""

    redis_settings = RedisSettings.from_dsn(REDIS_URL)
    functions = [check_for_new_transcripts, fetch_earnings_calendar_job]
    cron_jobs = [
        cron(check_for_new_transcripts, hour=6, minute=0),
        cron(fetch_earnings_calendar_job, hour=5, minute=0),
    ]

    async def on_shutdown(self, ctx: dict[str, Any]) -> None:
        await engine.dispose()
