"""
On-demand historical filing fetch for subscriber portfolio companies with sparse data.

Triggered after Plaid holdings sync or when a user adds a company manually.
Runs as a fire-and-forget asyncio task so API responses are not blocked.
"""

from __future__ import annotations

import asyncio
import logging
import time as time_module
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Company, Filing
from backend.app.on_demand_build import _lookup_cik_from_sec
from backend.workers.edgar.seed_fmp import (
    RunStats as FilingRunStats,
    fetch_fmp_filings_last_two_years,
    process_one_filing,
)
from backend.workers.fmp.client import FmpClient
from backend.workers.insider.seed_insider import (
    RunStats as InsiderRunStats,
    SecClient,
    fetch_efts_form4,
    process_one_form4,
)
from backend.workers.transcripts.seed_fmp_transcripts import (
    fetch_transcripts_for_ticker,
    process_transcript,
    store_transcript,
    transcript_exists_ticker_quarter,
)

logger = logging.getLogger(__name__)

MIN_FILINGS_THRESHOLD = 2
FETCH_TIMEOUT_SEC = 300
FAST_EMBED_BATCH_SIZE = 32
FAST_EMBED_BATCH_DELAY_SEC = 0.5
FETCH_CONCURRENCY = 2

_background_tasks: set[asyncio.Task[None]] = set()
_inflight_tickers: set[str] = set()


@dataclass
class OnDemandFetchResult:
    ticker: str
    user_id: UUID
    filings_found: int = 0
    filings_processed: int = 0
    transcripts_stored: int = 0
    insider_stored: int = 0
    processing_time_sec: float = 0.0
    skipped: bool = False
    error: Optional[str] = None


async def count_filings_for_ticker(ticker: str) -> int:
    """Return number of filings stored for a ticker."""
    symbol = ticker.upper()
    async with AsyncSessionLocal() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(Filing)
            .where(Filing.ticker == symbol)
        )
        return int(count or 0)


async def _get_company_data_status(ticker: str) -> Optional[str]:
    symbol = ticker.upper()
    async with AsyncSessionLocal() as session:
        company = await session.scalar(
            select(Company.data_status).where(Company.ticker == symbol)
        )
        return company


async def _set_data_status(ticker: str, status: str) -> None:
    symbol = ticker.upper()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        company = await session.scalar(select(Company).where(Company.ticker == symbol))
        if company is None:
            return
        company.data_status = status
        if status == "complete":
            company.build_status = "ready"
            company.data_fetch_started_at = None
        elif status == "fetching":
            company.build_status = "building"
            company.data_fetch_started_at = now
        elif status == "unavailable":
            company.build_status = "ready"
            company.data_fetch_started_at = None
        await session.commit()


async def apply_fetch_timeouts() -> None:
    """Mark stale fetching companies as unavailable after FETCH_TIMEOUT_SEC."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=FETCH_TIMEOUT_SEC)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company).where(
                Company.data_status.in_(("fetching", "pending")),
                Company.data_fetch_started_at.is_not(None),
                Company.data_fetch_started_at < cutoff,
            )
        )
        for company in result.scalars().all():
            count = await count_filings_for_ticker(company.ticker)
            if count < MIN_FILINGS_THRESHOLD:
                company.data_status = "unavailable"
                company.build_status = "ready"
                company.data_fetch_started_at = None
        await session.commit()


async def _ensure_company(ticker: str) -> Company:
    symbol = ticker.upper()
    async with AsyncSessionLocal() as session:
        company = await session.scalar(select(Company).where(Company.ticker == symbol))
        if company is None:
            cik = await _lookup_cik_from_sec(symbol)
            company = Company(
                ticker=symbol,
                company_name=symbol,
                cik_number=cik,
                build_status="building",
                data_status="fetching",
            )
            session.add(company)
        else:
            company.build_status = "building"
            company.data_status = "fetching"
            if not company.cik_number:
                cik = await _lookup_cik_from_sec(symbol)
                if cik:
                    company.cik_number = cik
        await session.commit()
        await session.refresh(company)
        return company


async def _fetch_filings_for_company(company: Company) -> tuple[int, int]:
    """FMP historical 10-K/10-Q/8-K through full filing pipeline. Returns (found, processed)."""
    ticker = company.ticker.upper()
    stats = FilingRunStats()
    filings_found = 0
    filings_processed = 0

    async with FmpClient() as fmp:
        filings = await fetch_fmp_filings_last_two_years(fmp, ticker)
        filings_found = len(filings)
        for filing in filings:
            try:
                before = stats.filings_processed
                await process_one_filing(
                    company,
                    filing,
                    stats,
                    fast_embed=True,
                )
                if stats.filings_processed > before:
                    filings_processed += 1
            except Exception as exc:
                logger.error(
                    "On-demand filing failed %s %s: %s",
                    ticker,
                    filing.accession_number,
                    exc,
                    exc_info=True,
                )
                stats.filings_failed += 1

    return filings_found, filings_processed


async def _fetch_transcripts_for_company(company: Company) -> int:
    ticker = company.ticker.upper()
    name = company.company_name or ticker
    stored = 0

    async with FmpClient() as fmp:
        items = await fetch_transcripts_for_ticker(fmp, ticker, name)
        for data in items:
            if await transcript_exists_ticker_quarter(
                data.ticker,
                data.fiscal_quarter,
                data.fiscal_year,
            ):
                continue
            try:
                transcript_id = await store_transcript(data)
                if not transcript_id:
                    continue
                proc = await process_transcript(
                    transcript_id,
                    voyage_batch_size=FAST_EMBED_BATCH_SIZE,
                    voyage_batch_delay_sec=FAST_EMBED_BATCH_DELAY_SEC,
                )
                if proc.get("success"):
                    stored += 1
            except Exception as exc:
                logger.error(
                    "On-demand transcript failed %s %s %s: %s",
                    ticker,
                    data.fiscal_quarter,
                    data.fiscal_year,
                    exc,
                    exc_info=True,
                )

    return stored


async def _fetch_insider_for_company(company: Company) -> int:
    ticker = company.ticker.upper()
    cik = company.cik_number
    if not cik:
        cik = await _lookup_cik_from_sec(ticker)
        if cik:
            async with AsyncSessionLocal() as session:
                row = await session.scalar(select(Company).where(Company.ticker == ticker))
                if row:
                    row.cik_number = cik
                    await session.commit()
        else:
            logger.warning("On-demand insider skipped %s: no CIK", ticker)
            return 0

    stats = InsiderRunStats()
    async with SecClient() as sec:
        try:
            form4_list = await fetch_efts_form4(sec, ticker, cik)
        except Exception as exc:
            logger.error("On-demand EFTS failed %s: %s", ticker, exc, exc_info=True)
            return 0

        for form4 in form4_list:
            try:
                await process_one_form4(sec, company, form4, stats)
            except Exception as exc:
                logger.error(
                    "On-demand Form 4 failed %s %s: %s",
                    ticker,
                    form4.accession_number,
                    exc,
                    exc_info=True,
                )
                stats.transactions_failed += 1

    return stats.transactions_stored


async def fetch_ticker_on_demand(ticker: str, user_id: UUID) -> OnDemandFetchResult:
    """Run full on-demand ingest for one ticker."""
    symbol = ticker.upper()
    started = time_module.monotonic()
    result = OnDemandFetchResult(ticker=symbol, user_id=user_id)

    try:
        existing = await count_filings_for_ticker(symbol)
        if existing >= MIN_FILINGS_THRESHOLD:
            result.skipped = True
            await _set_data_status(symbol, "complete")
            return result

        company = await _ensure_company(symbol)

        filings_found, filings_processed = await _fetch_filings_for_company(company)
        result.filings_found = filings_found
        result.filings_processed = filings_processed

        result.transcripts_stored = await _fetch_transcripts_for_company(company)
        result.insider_stored = await _fetch_insider_for_company(company)

        final_count = await count_filings_for_ticker(symbol)
        if final_count >= MIN_FILINGS_THRESHOLD:
            await _set_data_status(symbol, "complete")
        elif filings_processed == 0 and filings_found == 0:
            await _set_data_status(symbol, "unavailable")
        else:
            await _set_data_status(symbol, "complete")

        try:
            from backend.services.company_enrichment import enrich_company_completely

            await enrich_company_completely(symbol)
        except Exception:
            logger.exception("FMP enrichment failed for %s after on-demand fetch", symbol)
    except Exception as exc:
        result.error = str(exc)
        logger.exception("On-demand fetch failed for %s (user %s)", symbol, user_id)
        try:
            count = await count_filings_for_ticker(symbol)
            await _set_data_status(
                symbol, "complete" if count >= MIN_FILINGS_THRESHOLD else "unavailable"
            )
        except Exception:
            pass
    finally:
        result.processing_time_sec = time_module.monotonic() - started
        _inflight_tickers.discard(symbol)
        logger.info(
            "ON_DEMAND_FETCH ticker=%s user_id=%s filings_found=%s filings_processed=%s "
            "transcripts_stored=%s insider_stored=%s processing_time_sec=%.1f skipped=%s error=%s",
            result.ticker,
            result.user_id,
            result.filings_found,
            result.filings_processed,
            result.transcripts_stored,
            result.insider_stored,
            result.processing_time_sec,
            result.skipped,
            result.error,
        )

    return result


async def _filter_tickers_needing_fetch(tickers: list[str]) -> list[str]:
    needed: list[str] = []
    seen: set[str] = set()
    for raw in tickers:
        symbol = raw.strip().upper()
        if not symbol or symbol == "UNKNOWN" or symbol in seen:
            continue
        seen.add(symbol)

        if symbol in _inflight_tickers:
            continue

        status = await _get_company_data_status(symbol)
        if status == "fetching":
            continue

        count = await count_filings_for_ticker(symbol)
        if count >= MIN_FILINGS_THRESHOLD:
            if status != "complete":
                await _set_data_status(symbol, "complete")
            continue

        needed.append(symbol)
    return needed


async def _run_on_demand_batch(tickers: list[str], user_id: UUID) -> None:
    sem = asyncio.Semaphore(FETCH_CONCURRENCY)

    async def _run_one(symbol: str) -> None:
        async with sem:
            _inflight_tickers.add(symbol)
            await fetch_ticker_on_demand(symbol, user_id)

    await asyncio.gather(*[_run_one(t) for t in tickers], return_exceptions=True)


async def trigger_on_demand_fetch(tickers: list[str], user_id: UUID) -> list[str]:
    """
    Queue background FMP historical fetch for tickers with fewer than 2 filings.

    Returns the list of tickers queued (empty if none needed).
    """
    await apply_fetch_timeouts()
    needed = await _filter_tickers_needing_fetch(tickers)
    if not needed:
        return []

    for symbol in needed:
        async with AsyncSessionLocal() as session:
            company = await session.scalar(select(Company).where(Company.ticker == symbol))
            if company is None:
                cik = await _lookup_cik_from_sec(symbol)
                company = Company(
                    ticker=symbol,
                    company_name=symbol,
                    cik_number=cik,
                    build_status="building",
                    data_status="pending",
                )
                session.add(company)
            else:
                company.data_status = "pending"
                company.data_fetch_started_at = datetime.now(timezone.utc)
            await session.commit()

    task = asyncio.create_task(_run_on_demand_batch(needed, user_id))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    logger.info(
        "ON_DEMAND_FETCH queued user_id=%s tickers=%s",
        user_id,
        ",".join(needed),
    )
    return needed
