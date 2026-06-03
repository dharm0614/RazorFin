"""
Live EDGAR RSS poller — thin orchestration over existing ingest, embed, delta, and alert pipelines.

Run continuously:
  python -m backend.workers.polling.live_poller

Local smoke test (5 minutes):
  python -m backend.workers.polling.live_poller --run-seconds 300
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import time as time_module
from dataclasses import dataclass, field
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Any, Final, Optional
from uuid import UUID

import httpx
from aiohttp import web
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import InsiderTransaction, PollingState
from backend.workers.alerts.engine import _subscriber_user_ids
from backend.workers.edgar.poller import (
    ATOM_URL_TEMPLATE,
    SEC_USER_AGENT,
    EdgarFeedEntry,
    SecRateLimiter,
    accession_exists,
    build_filing_index_url,
    fetch_with_retry,
    find_primary_document_url,
    load_sec_ticker_map,
    parse_atom_feed,
    resolve_ticker,
)
from backend.workers.edgar.seed_historical import (
    EftsFiling,
    PARSE_METHOD_CHEAP,
    clean_cheap_parse_text,
    extract_text_from_document,
    store_pending_filing,
)
from backend.workers.edgar.seed_historical_docs import normalize_accession
from backend.workers.insider.monitor import (
    _cluster_buy_count,
    _months_since_last_purchase,
    parse_form4,
    score_insider_transaction,
)
from backend.workers.insider.alerts import process_insider_alert
from backend.workers.processing.filing_processor import (
    FAST_EMBED_BATCH_DELAY_SEC,
    FAST_EMBED_BATCH_SIZE,
    process_filing_record,
)
from backend.workers.scheduler import configure_scheduler

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "live_poller.log"

FILING_FEED_INTERVAL_SEC: Final[int] = 60
FORM4_FEED_INTERVAL_SEC: Final[int] = 300
HEALTH_PORT: Final[int] = int(os.getenv("LIVE_POLLER_HEALTH_PORT", "8001"))

FILING_FEED_TYPES: Final[tuple[str, ...]] = ("10-K", "10-Q", "8-K", "20-F", "6-K")
DB_MAX_RETRIES: Final[int] = 5
DB_BACKOFF_BASE_SEC: Final[float] = 1.0


@dataclass
class PollerRuntimeState:
    status: str = "starting"
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    filings_processed: int = 0
    filings_skipped_no_subscribers: int = 0
    form4_processed: int = 0
    last_feed_check: dict[str, Optional[str]] = field(default_factory=dict)

    def to_health_json(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "started_at": self.started_at.isoformat(),
            "filings_processed_since_startup": self.filings_processed,
            "filings_skipped_no_subscribers": self.filings_skipped_no_subscribers,
            "form4_processed_since_startup": self.form4_processed,
            "last_check": dict(self.last_feed_check),
        }


_runtime_state = PollerRuntimeState()
_state_lock = asyncio.Lock()


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    file_handler = TimedRotatingFileHandler(
        LOG_FILE,
        when="midnight",
        interval=1,
        backupCount=7,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    root.addHandler(stream)
    root.addHandler(file_handler)


async def db_retry(operation: str, coro_factory: Any) -> Any:
    """Run an async DB operation with exponential backoff."""
    last_exc: Optional[Exception] = None
    for attempt in range(DB_MAX_RETRIES):
        try:
            return await coro_factory()
        except SQLAlchemyError as exc:
            last_exc = exc
            wait = DB_BACKOFF_BASE_SEC * (2**attempt)
            logger.warning(
                "Database error during %s (attempt %s/%s), retrying in %.1fs: %s",
                operation,
                attempt + 1,
                DB_MAX_RETRIES,
                wait,
                exc,
            )
            await asyncio.sleep(wait)
    logger.critical(
        "Database operation %s failed after %s retries: %s",
        operation,
        DB_MAX_RETRIES,
        last_exc,
    )
    raise last_exc  # type: ignore[misc]


async def has_subscribers(ticker: str) -> tuple[bool, int]:
    user_ids = await db_retry(
        f"subscriber lookup {ticker}",
        lambda: _subscriber_user_ids(ticker),
    )
    return len(user_ids) > 0, len(user_ids)


async def form4_accession_exists(accession_number: str) -> bool:
    acc = normalize_accession(accession_number)

    async def _check() -> bool:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(InsiderTransaction.id)
                .where(InsiderTransaction.form4_accession_number == acc)
                .limit(1)
            )
            return result.scalar_one_or_none() is not None

    return await db_retry(f"form4 exists {acc}", _check)


async def load_polling_state(feed_type: str) -> Optional[PollingState]:
    async def _load() -> Optional[PollingState]:
        async with AsyncSessionLocal() as session:
            return await session.scalar(
                select(PollingState).where(PollingState.feed_type == feed_type)
            )

    return await db_retry(f"load polling_state {feed_type}", _load)


async def save_polling_state(
    feed_type: str,
    *,
    last_accession: Optional[str] = None,
) -> None:
    now = datetime.now(timezone.utc)
    acc_norm = normalize_accession(last_accession) if last_accession else None

    async def _save() -> None:
        async with AsyncSessionLocal() as session:
            existing = await session.scalar(
                select(PollingState).where(PollingState.feed_type == feed_type)
            )
            if existing:
                existing.last_checked = now
                if acc_norm:
                    existing.last_accession_number = acc_norm
            else:
                session.add(
                    PollingState(
                        feed_type=feed_type,
                        last_checked=now,
                        last_accession_number=acc_norm,
                    )
                )
            await session.commit()

    await db_retry(f"save polling_state {feed_type}", _save)


def _entries_to_process(
    entries: list[EdgarFeedEntry],
    last_accession: Optional[str],
) -> list[EdgarFeedEntry]:
    """
    Atom feeds list newest filings first. Stop when we reach the last processed accession.
    """
    if not entries:
        return []
    watermark = normalize_accession(last_accession) if last_accession else None
    pending: list[EdgarFeedEntry] = []
    for entry in entries:
        acc = normalize_accession(entry.accession_number)
        if watermark and acc == watermark:
            break
        pending.append(entry)
    return pending


async def fetch_feed(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    feed_type: str,
) -> list[EdgarFeedEntry]:
    url = ATOM_URL_TEMPLATE.format(filing_type=feed_type)
    try:
        xml_text = await fetch_with_retry(client, rate_limiter, url)
        entries = parse_atom_feed(xml_text)
        logger.info(
            "RSS feed check %s at %s — %s entries",
            feed_type,
            datetime.now(timezone.utc).isoformat(),
            len(entries),
        )
        return entries
    except Exception as exc:
        logger.error(
            "RSS feed fetch failed for %s (will retry next cycle): %s",
            feed_type,
            exc,
            exc_info=True,
        )
        return []


async def fetch_filing_document(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    entry: EdgarFeedEntry,
) -> Optional[str]:
    index_url = build_filing_index_url(entry.cik, entry.accession_number)
    index_html = await fetch_with_retry(client, rate_limiter, index_url)
    document_url = find_primary_document_url(index_html, index_url, entry.filing_type)
    if not document_url:
        logger.error(
            "No primary document for %s accession %s",
            entry.filing_type,
            entry.accession_number,
        )
        return None
    raw_content = await fetch_with_retry(client, rate_limiter, document_url)
    extracted = extract_text_from_document(raw_content)
    return clean_cheap_parse_text(extracted)


async def process_filing_entry(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    entry: EdgarFeedEntry,
    ticker_map: dict[str, str],
) -> bool:
    accession = normalize_accession(entry.accession_number)

    async def _exists() -> bool:
        async with AsyncSessionLocal() as session:
            return await accession_exists(session, accession)

    if await db_retry(f"accession exists {accession}", _exists):
        logger.debug("Skipping existing accession %s", accession)
        return True

    async def _resolve() -> str:
        async with AsyncSessionLocal() as session:
            return await resolve_ticker(
                session, entry.cik, entry.company_name, ticker_map
            )

    ticker = await db_retry(f"resolve ticker {accession}", _resolve)
    logger.info(
        "New filing detected ticker=%s type=%s accession=%s",
        ticker,
        entry.filing_type,
        accession,
    )
    subscribed, subscriber_count = await has_subscribers(ticker)
    if not subscribed:
        logger.info(
            "Skipping filing %s %s %s — no subscribers own this company",
            ticker,
            entry.filing_type,
            accession,
        )
        async with _state_lock:
            _runtime_state.filings_skipped_no_subscribers += 1
        return True

    started = time_module.monotonic()
    try:
        cleaned = await fetch_filing_document(client, rate_limiter, entry)
        if not cleaned or len(cleaned.strip()) < 200:
            logger.warning(
                "Empty document after cheap parse %s %s",
                ticker,
                accession,
            )
            return False

        filing_stub = EftsFiling(
            accession_number=accession,
            accession_dashed=entry.accession_number,
            filing_type=entry.filing_type,
            filed_at=entry.filed_at,
            cik=entry.cik,
        )

        async def _store() -> Optional[UUID]:
            return await store_pending_filing(ticker, filing_stub, cleaned)

        filing_id = await db_retry(f"store filing {accession}", _store)
        if filing_id is None:
            logger.error("Failed to store filing %s %s", ticker, accession)
            return False

        # process_filing_record runs chunk/embed/Pinecone, health score, delta, alerts, push.
        result = await process_filing_record(
            filing_id,
            ticker,
            cleaned_text=cleaned,
            parse_method=PARSE_METHOD_CHEAP,
            voyage_batch_size=FAST_EMBED_BATCH_SIZE,
            voyage_batch_delay_sec=FAST_EMBED_BATCH_DELAY_SEC,
        )
        if not result.success:
            logger.error(
                "Pipeline failed %s %s: %s",
                ticker,
                accession,
                result.error,
            )
            return False

        elapsed = time_module.monotonic() - started
        logger.info(
            "Filing processed %s %s %s — duration=%.2fs subscribers=%s "
            "(delta compare + alerts via filing_processor)",
            ticker,
            entry.filing_type,
            accession,
            elapsed,
            subscriber_count,
        )

        async with _state_lock:
            _runtime_state.filings_processed += 1
        return True

    except Exception as exc:
        logger.error(
            "Filing processing failed %s %s: %s",
            ticker,
            accession,
            exc,
            exc_info=True,
        )
        return False


async def process_form4_entry(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    entry: EdgarFeedEntry,
    ticker_map: dict[str, str],
) -> None:
    accession = normalize_accession(entry.accession_number)
    logger.info(
        "New Form 4 detected CIK=%s accession=%s",
        entry.cik,
        accession,
    )

    if await form4_accession_exists(accession):
        return

    async def _resolve() -> str:
        async with AsyncSessionLocal() as session:
            return await resolve_ticker(
                session, entry.cik, entry.company_name, ticker_map
            )

    ticker = await db_retry(f"resolve ticker form4 {accession}", _resolve)
    subscribed, subscriber_count = await has_subscribers(ticker)
    if not subscribed:
        logger.info(
            "Skipping Form 4 %s %s — no subscribers own this company",
            ticker,
            accession,
        )
        return

    started = time_module.monotonic()
    try:
        index_url = build_filing_index_url(entry.cik, entry.accession_number)
        index_html = await fetch_with_retry(client, rate_limiter, index_url)
        document_url = find_primary_document_url(index_html, index_url, "4")
        if not document_url:
            logger.error("No Form 4 XML for accession %s", accession)
            return
        xml_text = await fetch_with_retry(client, rate_limiter, document_url)

        parsed_list = parse_form4(xml_text, ticker, accession)
        alerts_created = 0
        pushes_sent = 0

        for parsed in parsed_list:
            as_of = parsed.transaction_date or datetime.now(timezone.utc)
            cluster = await _cluster_buy_count(parsed.ticker, as_of)
            months = await _months_since_last_purchase(
                parsed.ticker, parsed.filer_name, as_of
            )
            significance, summary = score_insider_transaction(
                parsed,
                cluster_buy_count=cluster,
                months_since_prior_buy=months,
            )
            if significance == "low":
                continue

            result = await process_insider_alert(parsed, significance, summary)
            alerts_created += int(result.get("alerts_created", 0))
            pushes_sent += int(result.get("pushes_sent", 0))
            logger.info(
                "Insider alert %s significance=%s subscribers=%s pushes=%s",
                parsed.ticker,
                significance,
                subscriber_count,
                result.get("pushes_sent", 0),
            )

        elapsed = time_module.monotonic() - started
        logger.info(
            "Form 4 processed ticker=%s accession=%s duration=%.2fs alerts=%s",
            ticker,
            accession,
            elapsed,
            alerts_created,
        )
        if pushes_sent:
            logger.info(
                "Push notifications sent for Form 4 %s — count=%s",
                ticker,
                pushes_sent,
            )

        async with _state_lock:
            _runtime_state.form4_processed += 1

    except Exception as exc:
        logger.error(
            "Form 4 processing failed %s %s: %s",
            ticker,
            accession,
            exc,
            exc_info=True,
        )


async def poll_filing_feed(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    feed_type: str,
    ticker_map: dict[str, str],
) -> None:
    state = await load_polling_state(feed_type)
    last_acc = state.last_accession_number if state else None
    entries = await fetch_feed(client, rate_limiter, feed_type)

    if state is None and entries:
        head = normalize_accession(entries[0].accession_number)
        await save_polling_state(feed_type, last_accession=head)
        logger.info(
            "Initialized %s watermark to %s (skipping RSS backlog on first run)",
            feed_type,
            head,
        )
        async with _state_lock:
            _runtime_state.last_feed_check[feed_type] = (
                datetime.now(timezone.utc).isoformat()
            )
        return

    to_process = _entries_to_process(entries, last_acc)
    for entry in reversed(to_process):
        try:
            await process_filing_entry(client, rate_limiter, entry, ticker_map)
        except Exception as exc:
            logger.error(
                "Unhandled error on %s entry %s: %s",
                feed_type,
                entry.accession_number,
                exc,
                exc_info=True,
            )

    if entries:
        await save_polling_state(
            feed_type,
            last_accession=entries[0].accession_number,
        )

    async with _state_lock:
        _runtime_state.last_feed_check[feed_type] = datetime.now(timezone.utc).isoformat()


async def poll_form4_feed(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    ticker_map: dict[str, str],
) -> None:
    feed_type = "form4"
    state = await load_polling_state(feed_type)
    last_acc = state.last_accession_number if state else None
    entries = await fetch_feed(client, rate_limiter, "4")

    if state is None and entries:
        head = normalize_accession(entries[0].accession_number)
        await save_polling_state(feed_type, last_accession=head)
        logger.info(
            "Initialized form4 watermark to %s (skipping RSS backlog on first run)",
            head,
        )
        async with _state_lock:
            _runtime_state.last_feed_check[feed_type] = (
                datetime.now(timezone.utc).isoformat()
            )
        return

    to_process = _entries_to_process(entries, last_acc)
    for entry in reversed(to_process):
        if entry.filing_type != "4":
            continue
        try:
            await process_form4_entry(client, rate_limiter, entry, ticker_map)
        except Exception as exc:
            logger.error(
                "Unhandled Form 4 error %s: %s",
                entry.accession_number,
                exc,
                exc_info=True,
            )

    if entries:
        await save_polling_state(
            feed_type,
            last_accession=entries[0].accession_number,
        )

    async with _state_lock:
        _runtime_state.last_feed_check[feed_type] = datetime.now(timezone.utc).isoformat()


async def health_handler(_request: web.Request) -> web.Response:
    async with _state_lock:
        payload = _runtime_state.to_health_json()
    return web.json_response(payload)


async def start_health_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", HEALTH_PORT)
    await site.start()
    logger.info("Health server listening on port %s (GET /health)", HEALTH_PORT)
    return runner


async def run_poller_loop(*, run_seconds: Optional[float] = None) -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    setup_logging()

    if not os.getenv("VOYAGE_API_KEY"):
        logger.error("VOYAGE_API_KEY must be set")
        sys.exit(1)
    if not os.getenv("ANTHROPIC_API_KEY"):
        logger.error("ANTHROPIC_API_KEY must be set (delta comparison)")
        sys.exit(1)

    async with _state_lock:
        _runtime_state.status = "running"

    health_runner = await start_health_server()
    job_scheduler = configure_scheduler()
    job_scheduler.start()
    rate_limiter = SecRateLimiter(max_per_second=10.0)
    headers = {"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}
    loop_started = time_module.monotonic()
    last_filing_poll = 0.0
    last_form4_poll = 0.0

    try:
        async with httpx.AsyncClient(headers=headers, timeout=120.0) as client:
            ticker_map = await load_sec_ticker_map(client, rate_limiter)
            logger.info(
                "Live poller started — filing feeds every %ss, Form 4 every %ss; "
                "scheduled: weekly enrichment Sun 02:00 UTC, earnings sync daily 06:00 UTC",
                FILING_FEED_INTERVAL_SEC,
                FORM4_FEED_INTERVAL_SEC,
            )

            while True:
                now = time_module.monotonic()
                if (
                    run_seconds is not None
                    and (now - loop_started) >= run_seconds
                ):
                    logger.info("Run duration limit reached (%.0fs)", run_seconds)
                    break

                if now - last_filing_poll >= FILING_FEED_INTERVAL_SEC:
                    for feed_type in FILING_FEED_TYPES:
                        try:
                            await poll_filing_feed(
                                client, rate_limiter, feed_type, ticker_map
                            )
                        except Exception as exc:
                            logger.exception(
                                "Filing feed cycle error %s: %s",
                                feed_type,
                                exc,
                            )
                    last_filing_poll = now

                if now - last_form4_poll >= FORM4_FEED_INTERVAL_SEC:
                    try:
                        await poll_form4_feed(client, rate_limiter, ticker_map)
                    except Exception as exc:
                        logger.exception("Form 4 feed cycle error: %s", exc)
                    last_form4_poll = now

                await asyncio.sleep(1.0)

    finally:
        async with _state_lock:
            _runtime_state.status = "stopped"
        job_scheduler.shutdown(wait=False)
        await health_runner.cleanup()
        await engine.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RazorFin live EDGAR RSS poller")
    parser.add_argument(
        "--run-seconds",
        type=float,
        metavar="N",
        help="Exit after N seconds (local testing; default: run forever)",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        asyncio.run(run_poller_loop(run_seconds=args.run_seconds))
    except KeyboardInterrupt:
        logger.info("Live poller stopped by user")
        sys.exit(0)


if __name__ == "__main__":
    main()
