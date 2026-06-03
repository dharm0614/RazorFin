"""APScheduler cron jobs for the Railway live-poller service."""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from backend.workers.fmp.sync_earnings_dates import sync_earnings_dates
from backend.workers.weekly_enrichment_refresh import refresh_active_portfolio_companies

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone="UTC")


def configure_scheduler() -> AsyncIOScheduler:
    """Register cron jobs. Safe to call multiple times (replace_existing=True)."""
    scheduler.add_job(
        refresh_active_portfolio_companies,
        trigger="cron",
        day_of_week="sun",
        hour=2,
        minute=0,
        id="weekly_enrichment_refresh",
        replace_existing=True,
    )
    scheduler.add_job(
        sync_earnings_dates,
        trigger="cron",
        hour=6,
        minute=0,
        id="daily_earnings_sync",
        replace_existing=True,
    )
    logger.info(
        "Scheduled jobs: weekly_enrichment_refresh (Sun 02:00 UTC), "
        "daily_earnings_sync (daily 06:00 UTC)"
    )
    return scheduler
