"""
Earnings calendar sync and daily new-transcript checks via SEC EDGAR 8-K filings.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select, update

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Transcript
from backend.app.redis_client import REDIS_URL
from backend.workers.transcripts.processor import process_transcript
from backend.workers.transcripts.scraper import (
    EdgarClient,
    find_earnings_8k_filings,
    scrape_latest_transcript,
)

logger = logging.getLogger(__name__)

EARNINGS_LOOKBACK_DAYS = 90
NEXT_EARNINGS_ESTIMATE_DAYS = 90


async def fetch_earnings_calendar(tickers: list[str] | None = None) -> int:
    """
    Set companies.expected_earnings_date from recent EDGAR 8-K earnings filings.

    Uses the most recent earnings-related 8-K filing date plus an estimated
    days-until-next-report for companies with a fresh 8-K; otherwise leaves unchanged.
    """
    async with AsyncSessionLocal() as session:
        if tickers:
            result = await session.execute(
                select(Company).where(
                    Company.ticker.in_([t.upper() for t in tickers]),
                    Company.cik_number.isnot(None),
                    Company.company_name.isnot(None),
                )
            )
        else:
            result = await session.execute(
                select(Company).where(
                    ~Company.ticker.like("CIK%"),
                    Company.cik_number.isnot(None),
                    Company.company_name.isnot(None),
                )
            )
        companies = list(result.scalars().all())

    if not companies:
        return 0

    updated = 0
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=EARNINGS_LOOKBACK_DAYS)

    async with EdgarClient() as client:
        for company in companies:
            try:
                filings = await find_earnings_8k_filings(
                    client,
                    company_name=company.company_name or company.ticker,
                    cik=company.cik_number or "",
                )
                if not filings:
                    continue

                latest = filings[0]
                if not latest.filed_at or latest.filed_at < recent_cutoff:
                    continue

                # Recent earnings 8-K → expected date for daily transcript check
                if latest.filed_at >= now - timedelta(days=14):
                    expected = latest.filed_at
                else:
                    expected = latest.filed_at + timedelta(
                        days=NEXT_EARNINGS_ESTIMATE_DAYS
                    )

                async with AsyncSessionLocal() as session:
                    await session.execute(
                        update(Company)
                        .where(Company.id == company.id)
                        .values(expected_earnings_date=expected)
                    )
                    await session.commit()
                updated += 1
            except Exception as exc:
                logger.error(
                    "EDGAR earnings calendar failed for %s: %s",
                    company.ticker,
                    exc,
                )

    logger.info(
        "Updated expected_earnings_date from EDGAR for %s companies",
        updated,
    )
    return updated


async def check_for_new_transcripts(ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    For companies with expected_earnings_date in the last 3 days, scrape latest
    EDGAR EX-99 exhibit transcript and embed.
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
                Company.cik_number.isnot(None),
            )
        )
        companies = list(result.scalars().all())

    summary["checked"] = len(companies)

    for company in companies:
        try:
            data = await scrape_latest_transcript(
                company.ticker,
                company_name=company.company_name or company.ticker,
                cik=company.cik_number or "",
            )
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
        except Exception as exc:
            summary["errors"] += 1
            logger.error("check_for_new_transcripts %s: %s", company.ticker, exc)

    logger.info("Daily EDGAR transcript check complete: %s", summary)
    return summary


async def fetch_earnings_calendar_job(ctx: dict[str, Any]) -> int:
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
