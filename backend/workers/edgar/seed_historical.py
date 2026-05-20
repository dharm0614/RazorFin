"""
Historical SEC filing seed: ingest 10-K, 10-Q, and 8-K filings (last 2 years) and
run the full filing pipeline synchronously (no Redis queue).

Run:
  python -m backend.workers.edgar.seed_historical
  python -m backend.workers.edgar.seed_historical --top300
  python -m backend.workers.edgar.seed_historical --full
  python -m backend.workers.edgar.seed_historical --ticker AAPL
  python -m backend.workers.edgar.seed_historical --resume
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time as time_module
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin
from uuid import UUID

import httpx
from dotenv import load_dotenv
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Filing
from backend.workers.edgar.poller import (
    SEC_USER_AGENT,
    SecRateLimiter,
    _normalize_cik,
    accession_exists,
    fetch_with_retry,
)
from backend.workers.edgar.top_companies import RUSSELL_1000_TICKERS, TOP_300_TICKERS
from backend.workers.processing.filing_processor import (
    process_filing_record as process_filing,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROGRESS_PATH = PROJECT_ROOT / "seed_progress.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"

SEED_FILING_TYPES: frozenset[str] = frozenset({"10-K", "10-Q", "8-K"})
YEARS_LOOKBACK = 2
AVG_FILINGS_PER_COMPANY = 18
LLAMAPARSE_COST_PER_PAGE = 0.003
AVG_PAGES_PER_FILING = 150
SECONDS_PER_FILING = 45
REQUEST_DELAY_SEC = 0.1
MAX_CONCURRENT_FILING_PROCESS = 3
PROGRESS_EVERY_N_COMPANIES = 5

_llamaparse_sem = asyncio.Semaphore(MAX_CONCURRENT_FILING_PROCESS)
_voyage_sem = asyncio.Semaphore(5)


@dataclass
class SeedStats:
    companies_completed: int = 0
    companies_total: int = 0
    filings_processed: int = 0
    filings_failed: int = 0
    filings_skipped: int = 0
    started_at: float = field(default_factory=time_module.monotonic)

    def estimated_cost(self) -> float:
        return self.filings_processed * AVG_PAGES_PER_FILING * LLAMAPARSE_COST_PER_PAGE

    def estimated_hours_remaining(self) -> float:
        remaining_filings = max(
            0,
            (self.companies_total - self.companies_completed) * AVG_FILINGS_PER_COMPANY,
        )
        return (remaining_filings * SECONDS_PER_FILING) / 3600.0


@dataclass(frozen=True, slots=True)
class SubmissionFiling:
    filing_type: str
    accession_number: str
    accession_dashed: str
    filed_at: Optional[datetime]


def _pad_cik(cik: str) -> str:
    digits = "".join(ch for ch in cik if ch.isdigit())
    return digits.zfill(10)


def build_filing_index_json_url(cik: str, accession_number: str) -> str:
    """EDGAR filing index JSON URL (accession without dashes in path/filename)."""
    cik_path = _normalize_cik(cik)
    accession_nodash = accession_number.replace("-", "")
    return (
        f"https://www.sec.gov/Archives/edgar/data/{cik_path}/"
        f"{accession_nodash}/{accession_nodash}-index.json"
    )


def build_document_url(cik: str, accession_number: str, filename: str) -> str:
    cik_path = _normalize_cik(cik)
    accession_nodash = accession_number.replace("-", "")
    base = f"https://www.sec.gov/Archives/edgar/data/{cik_path}/{accession_nodash}/"
    return urljoin(base, filename)


def _parse_index_items(index_payload: dict[str, Any]) -> list[dict[str, Any]]:
    directory = index_payload.get("directory") or {}
    items = directory.get("item")
    if items is None:
        return []
    if isinstance(items, dict):
        return [items]
    if isinstance(items, list):
        return [item for item in items if isinstance(item, dict)]
    return []


def find_primary_document_from_index(
    index_payload: dict[str, Any],
    cik: str,
    accession_number: str,
    filing_type: str,
) -> Optional[str]:
    """
    Pick the primary document URL from an EDGAR index.json payload.
    Prefer the first .htm/.html, otherwise the largest HTML file.
    """
    items = _parse_index_items(index_payload)
    if not items:
        return None

    filing_type_upper = filing_type.upper()
    htm_candidates: list[tuple[int, int, str]] = []

    for idx, item in enumerate(items):
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        lower = name.lower()
        if not lower.endswith((".htm", ".html")):
            continue
        if "index" in lower or lower.endswith(".xsl"):
            continue
        if len(lower) < 8 and lower.startswith("r") and lower.endswith(".htm"):
            continue

        size_raw = str(item.get("size") or "0")
        size_digits = "".join(ch for ch in size_raw if ch.isdigit())
        size = int(size_digits) if size_digits else 0
        bonus = 1_000_000_000 if filing_type_upper in lower else 0
        htm_candidates.append((bonus + size, -idx, name))

    if not htm_candidates:
        return None

    _, _, filename = max(htm_candidates, key=lambda row: row[0])
    return build_document_url(cik, accession_number, filename)


def _parse_filed_at(filed: str) -> Optional[datetime]:
    if not filed:
        return None
    try:
        return datetime.strptime(filed[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_recent_filings(
    payload: dict[str, Any],
    *,
    years: int = YEARS_LOOKBACK,
) -> list[SubmissionFiling]:
    """Extract 10-K, 10-Q, and 8-K filings from submissions JSON (last *years*)."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=365 * years)
    recent = payload.get("filings", {}).get("recent", {})
    forms = recent.get("form", []) or []
    accessions = recent.get("accessionNumber", []) or []
    filed_dates = recent.get("filingDate", []) or []

    results: list[SubmissionFiling] = []
    for form, accession, filed in zip(forms, accessions, filed_dates):
        base_form = (form or "").split("/")[0].upper()
        if base_form not in SEED_FILING_TYPES:
            continue
        filed_at = _parse_filed_at(str(filed or ""))
        if filed_at and filed_at < cutoff:
            continue
        accession_dashed = str(accession or "").strip()
        if not accession_dashed:
            continue
        results.append(
            SubmissionFiling(
                filing_type=base_form,
                accession_number=accession_dashed.replace("-", ""),
                accession_dashed=accession_dashed,
                filed_at=filed_at,
            )
        )
    return results


def print_startup_estimates(tickers: list[str]) -> None:
    n = len(tickers)
    total_filings = n * AVG_FILINGS_PER_COMPANY
    cost = total_filings * AVG_PAGES_PER_FILING * LLAMAPARSE_COST_PER_PAGE
    hours = (total_filings * SECONDS_PER_FILING) / 3600.0
    print("\n--- Historical SEC seed estimates ---")
    print(f"  Total tickers to process:     {n:,}")
    print(f"  Est. filings per company:   {AVG_FILINGS_PER_COMPANY}")
    print(f"  Total estimated filings:    {total_filings:,}")
    print(
        f"  Est. LlamaParse cost:       ${cost:,.2f} "
        f"(@ ${LLAMAPARSE_COST_PER_PAGE}/page, {AVG_PAGES_PER_FILING} pages/filing)"
    )
    print(f"  Est. processing time:       {hours:,.1f} hours (@ {SECONDS_PER_FILING}s/filing)")
    print()


def load_progress() -> dict[str, Any]:
    if not PROGRESS_PATH.exists():
        return {}
    try:
        return json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read %s: %s", PROGRESS_PATH, exc)
        return {}


def save_progress(
    *,
    mode: str,
    tickers: list[str],
    last_completed_ticker: Optional[str],
    stats: SeedStats,
) -> None:
    payload = {
        "mode": mode,
        "last_completed_ticker": last_completed_ticker,
        "companies_completed": stats.companies_completed,
        "filings_processed": stats.filings_processed,
        "filings_failed": stats.filings_failed,
        "filings_skipped": stats.filings_skipped,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "tickers_total": len(tickers),
    }
    PROGRESS_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def tickers_after_resume(tickers: list[str], progress: dict[str, Any], resume: bool) -> list[str]:
    if not resume or not progress:
        return tickers
    last = progress.get("last_completed_ticker")
    if not last:
        return tickers
    try:
        idx = tickers.index(last.upper())
        return tickers[idx + 1 :]
    except ValueError:
        return tickers


class SecClient:
    """SEC HTTP client with rate limiting and per-request delay."""

    def __init__(self) -> None:
        self._limiter = SecRateLimiter(max_per_second=10.0)
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> SecClient:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": SEC_USER_AGENT},
            timeout=120.0,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._client:
            await self._client.aclose()

    async def get_text(self, url: str) -> str:
        assert self._client is not None
        text = await fetch_with_retry(self._client, self._limiter, url)
        await asyncio.sleep(REQUEST_DELAY_SEC)
        return text

    async def get_json(self, url: str) -> dict[str, Any]:
        assert self._client is not None
        await self._limiter.acquire()
        response = await self._client.get(url, follow_redirects=True)
        await asyncio.sleep(REQUEST_DELAY_SEC)
        response.raise_for_status()
        return response.json()


async def lookup_company(ticker: str) -> Optional[Company]:
    async with AsyncSessionLocal() as session:
        return await session.scalar(select(Company).where(Company.ticker == ticker.upper()))


async def fetch_submissions(sec: SecClient, cik: str) -> dict[str, Any]:
    url = SUBMISSIONS_URL.format(cik=_pad_cik(cik))
    try:
        return await sec.get_json(url)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return {}
        raise


async def download_filing_text(
    sec: SecClient,
    cik: str,
    submission: SubmissionFiling,
) -> Optional[str]:
    index_url = build_filing_index_json_url(cik, submission.accession_number)
    try:
        index_payload = await sec.get_json(index_url)
    except Exception as exc:
        logger.error(
            "Index JSON failed %s %s: %s",
            submission.accession_number,
            index_url,
            exc,
        )
        return None

    doc_url = find_primary_document_from_index(
        index_payload, cik, submission.accession_number, submission.filing_type
    )
    if not doc_url:
        logger.error("No primary document in index for %s", submission.accession_number)
        return None

    try:
        return await sec.get_text(doc_url)
    except Exception as exc:
        logger.error("Document download failed %s: %s", doc_url, exc)
        return None


async def store_pending_filing(
    ticker: str,
    submission: SubmissionFiling,
    raw_text: str,
) -> Optional[UUID]:
    async with AsyncSessionLocal() as session:
        filing = Filing(
            ticker=ticker.upper(),
            filing_type=submission.filing_type,
            filed_at=submission.filed_at,
            accession_number=submission.accession_number,
            raw_text=raw_text,
            processing_status="pending",
        )
        session.add(filing)
        await session.commit()
        await session.refresh(filing)
        return filing.id


async def process_filing_with_limits(filing_id: UUID, ticker: str) -> bool:
    """Run full pipeline with concurrency limits for LlamaParse / Voyage."""
    async with _llamaparse_sem:
        async with _voyage_sem:
            try:
                result = await process_filing(filing_id, ticker.upper())
                return bool(result.success)
            except Exception as exc:
                logger.error("process_filing_record failed %s: %s", filing_id, exc, exc_info=True)
                return False


async def process_one_filing(
    sec: SecClient,
    ticker: str,
    cik: str,
    submission: SubmissionFiling,
    stats: SeedStats,
) -> None:
    async with AsyncSessionLocal() as session:
        if await accession_exists(session, submission.accession_number):
            stats.filings_skipped += 1
            return

    raw_text = await download_filing_text(sec, cik, submission)
    if not raw_text or len(raw_text.strip()) < 200:
        logger.warning(
            "Skipping %s %s — empty or tiny document",
            ticker,
            submission.accession_number,
        )
        stats.filings_failed += 1
        return

    try:
        filing_id = await store_pending_filing(ticker, submission, raw_text)
    except Exception as exc:
        logger.error(
            "DB insert failed %s %s: %s",
            ticker,
            submission.accession_number,
            exc,
            exc_info=True,
        )
        stats.filings_failed += 1
        return

    if filing_id is None:
        stats.filings_failed += 1
        return

    ok = await process_filing_with_limits(filing_id, ticker)
    if ok:
        stats.filings_processed += 1
    else:
        stats.filings_failed += 1


async def process_ticker(
    sec: SecClient,
    ticker: str,
    stats: SeedStats,
) -> None:
    company = await lookup_company(ticker)
    if company is None or not company.cik_number:
        logger.warning("No CIK in companies table for %s — skipping", ticker)
        return

    cik = company.cik_number
    try:
        payload = await fetch_submissions(sec, cik)
    except Exception as exc:
        logger.error("Submissions fetch failed for %s (CIK %s): %s", ticker, cik, exc)
        return

    filings = parse_recent_filings(payload)
    if not filings:
        logger.info("No recent 10-K/10-Q/8-K filings for %s", ticker)
        return

    batch_size = MAX_CONCURRENT_FILING_PROCESS
    for i in range(0, len(filings), batch_size):
        batch = filings[i : i + batch_size]
        await asyncio.gather(
            *[process_one_filing(sec, ticker, cik, sub, stats) for sub in batch],
            return_exceptions=True,
        )


def print_progress(stats: SeedStats, current_ticker: str) -> None:
    print(
        f"\n[progress] companies {stats.companies_completed}/{stats.companies_total} | "
        f"filings processed {stats.filings_processed} | "
        f"failed {stats.filings_failed} | skipped {stats.filings_skipped} | "
        f"est. cost ${stats.estimated_cost():,.2f} | "
        f"est. hours left {stats.estimated_hours_remaining():,.1f} | "
        f"last ticker {current_ticker}\n"
    )


async def run_seed(
    tickers: list[str],
    *,
    mode: str,
    resume: bool,
) -> int:
    progress = load_progress() if resume else {}
    work = tickers_after_resume(tickers, progress, resume)
    if resume and progress.get("last_completed_ticker"):
        print(f"Resuming after {progress['last_completed_ticker']} ({len(work)} tickers left)\n")

    stats = SeedStats(companies_total=len(work))
    if resume and progress:
        stats.companies_completed = int(progress.get("companies_completed", 0))
        stats.filings_processed = int(progress.get("filings_processed", 0))
        stats.filings_failed = int(progress.get("filings_failed", 0))
        stats.filings_skipped = int(progress.get("filings_skipped", 0))

    last_completed: Optional[str] = progress.get("last_completed_ticker") if resume else None

    async with SecClient() as sec:
        for ticker in work:
            ticker = ticker.upper()
            try:
                await process_ticker(sec, ticker, stats)
            except Exception as exc:
                logger.error("Ticker %s failed: %s", ticker, exc, exc_info=True)

            stats.companies_completed += 1
            last_completed = ticker
            save_progress(
                mode=mode,
                tickers=tickers,
                last_completed_ticker=last_completed,
                stats=stats,
            )

            if stats.companies_completed % PROGRESS_EVERY_N_COMPANIES == 0:
                print_progress(stats, ticker)

    print_progress(stats, last_completed or "")
    print(
        f"Done. Processed {stats.filings_processed} filings across "
        f"{stats.companies_completed} companies."
    )
    return 0 if stats.filings_failed == 0 else 1


def resolve_tickers(args: argparse.Namespace) -> tuple[list[str], str]:
    if args.ticker:
        return [args.ticker.upper()], "ticker"
    if args.full:
        return list(RUSSELL_1000_TICKERS), "full"
    return list(TOP_300_TICKERS), "top300"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Seed historical SEC filings (10-K, 10-Q, 8-K) and run full pipeline."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--top300",
        action="store_true",
        help="Process TOP_300_TICKERS only (default)",
    )
    group.add_argument(
        "--full",
        action="store_true",
        help="Process full RUSSELL_1000_TICKERS list",
    )
    group.add_argument(
        "--ticker",
        metavar="SYMBOL",
        help="Process a single ticker (testing)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from seed_progress.json after last completed ticker",
    )
    return parser


async def main_async() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    parser = build_parser()
    args = parser.parse_args()

    if not args.top300 and not args.full and not args.ticker:
        args.top300 = True

    tickers, mode = resolve_tickers(args)
    print_startup_estimates(tickers)

    if not os.getenv("LLAMAPARSE_API_KEY") or not os.getenv("VOYAGE_API_KEY"):
        print("LLAMAPARSE_API_KEY and VOYAGE_API_KEY must be set in .env")
        return 1

    try:
        return await run_seed(tickers, mode=mode, resume=args.resume)
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        sys.exit(asyncio.run(main_async()))
    except KeyboardInterrupt:
        print("\nInterrupted — progress saved in seed_progress.json")
        sys.exit(130)


if __name__ == "__main__":
    main()
