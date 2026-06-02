"""
Historical SEC filing seed via Financial Modeling Prep (replaces EDGAR EFTS scraping).

Run:
  python -m backend.workers.edgar.seed_fmp --top300 --fast-embed
  python -m backend.workers.edgar.seed_fmp --top300 --limit 1 --max-filings 2 --fast-embed

Parallel shards (same as seed_historical):
  --offset 0   --limit 75
  --offset 75  --limit 75
  ...
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import time as time_module
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

import httpx
from dotenv import load_dotenv

from backend.app.database import AsyncSessionLocal, DB_WRITE_BREATHING_SEC, engine
from backend.app.models import Company, Filing
from backend.workers.edgar.poller import SEC_USER_AGENT, accession_exists
from backend.workers.edgar.seed_historical import (
    PARSE_METHOD_CHEAP,
    clean_cheap_parse_text,
    extract_text_from_document,
    store_pending_filing,
)
from backend.workers.edgar.seed_historical_docs import (
    accession_from_sec_url,
    normalize_accession,
    parse_filed_at,
)
from backend.workers.edgar.top_companies import RUSSELL_1000_TICKERS, TOP_300_TICKERS
from backend.workers.fmp.client import FmpClient
from backend.workers.fmp.seed_common import (
    PROJECT_ROOT,
    load_companies_by_universe_rank,
    load_resume_checkpoint,
    log_company_progress,
    save_resume_checkpoint,
    setup_dual_logging,
    slice_companies_window,
)
from backend.workers.processing.filing_processor import process_filing_record

logger = logging.getLogger(__name__)

_DEFAULT_LOG = Path("/home/ubuntu/fmp_edgar.log")
_DEFAULT_RESUME = Path("/home/ubuntu/fmp_edgar_resume.json")


def _resolve_path(env_key: str, default: Path) -> Path:
    raw = os.getenv(env_key)
    if raw:
        return Path(raw)
    if default.parent.exists() or default.parent == Path("/home/ubuntu"):
        try:
            default.parent.mkdir(parents=True, exist_ok=True)
            return default
        except OSError:
            pass
    fallback_dir = PROJECT_ROOT / "logs"
    fallback_dir.mkdir(parents=True, exist_ok=True)
    return fallback_dir / default.name


LOG_PATH = _resolve_path("SEED_FMP_EDGAR_LOG", _DEFAULT_LOG)
RESUME_PATH = _resolve_path("SEED_FMP_EDGAR_RESUME", _DEFAULT_RESUME)

FILINGS_LOOKBACK_DAYS = 730
FAST_EMBED_BATCH_SIZE = 32
FAST_EMBED_BATCH_DELAY_SEC = 0.5
SEC_FETCH_DELAY_SEC = 0.5
SEED_FORMS = frozenset({"10-K", "10-Q", "8-K", "20-F", "6-K"})


@dataclass
class FmpFiling:
    accession_number: str
    filing_type: str
    filed_at: Optional[datetime]
    document_url: str


@dataclass
class RunStats:
    filings_processed: int = 0
    filings_skipped: int = 0
    filings_failed: int = 0


def _parse_fmp_filing_row(row: dict[str, Any]) -> Optional[FmpFiling]:
    doc_url = str(row.get("link") or row.get("finalLink") or "").strip()
    if not doc_url:
        return None

    acc_raw = (
        row.get("accessionNumber")
        or row.get("accession_number")
        or row.get("accessionNo")
        or ""
    )
    accession_dashed = str(acc_raw).strip() if acc_raw else ""
    if not accession_dashed:
        accession_dashed = accession_from_sec_url(doc_url) or ""
    if not accession_dashed:
        return None
    accession = normalize_accession(accession_dashed)

    form = str(row.get("type") or row.get("formType") or row.get("form") or "").upper()
    form = form.split("/")[0].strip()
    if form not in SEED_FORMS:
        return None

    filed_raw = (
        row.get("fillingDate")
        or row.get("filingDate")
        or row.get("filedAt")
        or row.get("acceptedDate")
        or ""
    )
    filed_at = parse_filed_at(str(filed_raw))

    return FmpFiling(
        accession_number=accession,
        filing_type=form,
        filed_at=filed_at,
        document_url=doc_url,
    )


async def fetch_fmp_filings_last_two_years(
    fmp: FmpClient,
    ticker: str,
) -> list[FmpFiling]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=FILINGS_LOOKBACK_DAYS)
    seen: set[str] = set()
    results: list[FmpFiling] = []

    try:
        rows = await fmp.stable_sec_filings(ticker, limit=100)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            rows = []
        else:
            raise

    for row in rows:
        filing = _parse_fmp_filing_row(row)
        if filing is None:
            continue
        if filing.filed_at and filing.filed_at < cutoff:
            continue
        if filing.accession_number in seen:
            continue
        seen.add(filing.accession_number)
        results.append(filing)

    results.sort(
        key=lambda f: f.filed_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return results


async def fetch_sec_document_text(url: str) -> str:
    headers = {"User-Agent": SEC_USER_AGENT}
    async with httpx.AsyncClient(
        headers=headers,
        timeout=120.0,
        follow_redirects=True,
    ) as client:
        response = await client.get(url)
        await asyncio.sleep(SEC_FETCH_DELAY_SEC)
        response.raise_for_status()
        return response.text


async def process_one_filing(
    company: Company,
    filing: FmpFiling,
    stats: RunStats,
    *,
    fast_embed: bool,
) -> None:
    ticker = company.ticker.upper()

    async with AsyncSessionLocal() as session:
        if await accession_exists(session, filing.accession_number):
            stats.filings_skipped += 1
            return

    try:
        raw_content = await fetch_sec_document_text(filing.document_url)
        extracted = extract_text_from_document(raw_content)
        cleaned = clean_cheap_parse_text(extracted)
    except Exception as exc:
        logger.error(
            "Document fetch/parse failed %s %s: %s",
            ticker,
            filing.accession_number,
            exc,
            exc_info=True,
        )
        stats.filings_failed += 1
        return

    if not cleaned or len(cleaned.strip()) < 200:
        logger.warning("Empty document %s %s", ticker, filing.accession_number)
        stats.filings_failed += 1
        return

    class _FilingStub:
        def __init__(self) -> None:
            self.accession_number = filing.accession_number
            self.filing_type = filing.filing_type
            self.filed_at = filing.filed_at

    try:
        filing_id = await store_pending_filing(ticker, _FilingStub(), cleaned)
    except Exception as exc:
        logger.error(
            "DB insert failed %s %s: %s",
            ticker,
            filing.accession_number,
            exc,
            exc_info=True,
        )
        stats.filings_failed += 1
        return

    if filing_id is None:
        stats.filings_failed += 1
        return

    await asyncio.sleep(DB_WRITE_BREATHING_SEC)

    voyage_batch_size = FAST_EMBED_BATCH_SIZE if fast_embed else None
    voyage_batch_delay = FAST_EMBED_BATCH_DELAY_SEC if fast_embed else None

    try:
        result = await process_filing_record(
            filing_id,
            ticker,
            cleaned_text=cleaned,
            parse_method=PARSE_METHOD_CHEAP,
            voyage_batch_size=voyage_batch_size,
            voyage_batch_delay_sec=voyage_batch_delay,
        )
        if result.success:
            stats.filings_processed += 1
            if filing.filing_type in ("20-F", "6-K"):
                async with AsyncSessionLocal() as session:
                    row = await session.scalar(
                        select(Company).where(Company.ticker == ticker)
                    )
                    if row:
                        row.is_foreign_filer = True
                        await session.commit()
        else:
            logger.error(
                "Pipeline failed %s %s: %s",
                ticker,
                filing.accession_number,
                result.error,
            )
            stats.filings_failed += 1
    except Exception as exc:
        logger.error(
            "Pipeline exception %s %s: %s",
            ticker,
            filing.accession_number,
            exc,
            exc_info=True,
        )
        stats.filings_failed += 1


async def run_seed(
    universe: list[str],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
    max_filings: Optional[int] = None,
    fast_embed: bool = False,
) -> int:
    all_companies = await load_companies_by_universe_rank(universe)
    companies = slice_companies_window(all_companies, offset=offset, limit=limit)

    resume = load_resume_checkpoint(RESUME_PATH)
    resume_rank = int(resume.get("last_universe_rank") or 0)
    resume_shard = int(
        resume.get("shard_offset") if resume.get("shard_offset") is not None else -1
    )
    if resume_shard == offset and resume_rank > offset:
        logger.info("Resume checkpoint: skipping universe ranks <= %s", resume_rank)
        companies = [
            c for i, c in enumerate(all_companies, start=1) if i > resume_rank and i > offset
        ]
        companies = slice_companies_window(companies, offset=0, limit=limit)

    embed_mode = (
        f"fast-embed (batch={FAST_EMBED_BATCH_SIZE}, delay={FAST_EMBED_BATCH_DELAY_SEC}s)"
        if fast_embed
        else "default-embed"
    )
    logger.info(
        "FMP EDGAR seed: %s companies (offset=%s limit=%s, %s)",
        len(companies),
        offset,
        limit if limit is not None else "none",
        embed_mode,
    )
    print(
        f"FMP EDGAR seed: {len(companies)} companies "
        f"(offset={offset}, limit={limit or 'none'}, {embed_mode})\n"
    )

    if not companies:
        print("No companies in shard.\n")
        return 0

    stats = RunStats()
    started = time_module.monotonic()

    async with FmpClient() as fmp:
        for idx, company in enumerate(companies, start=1):
            ticker = company.ticker.upper()
            universe_rank = offset + idx

            try:
                filings = await fetch_fmp_filings_last_two_years(fmp, ticker)
                if max_filings is not None and max_filings > 0:
                    filings = filings[:max_filings]

                log_company_progress(
                    label="FMP EDGAR",
                    idx=idx,
                    total=len(companies),
                    universe_rank=universe_rank,
                    ticker=ticker,
                    extra=f"filings={len(filings)} processed={stats.filings_processed}",
                )

                for filing in filings:
                    try:
                        await process_one_filing(
                            company,
                            filing,
                            stats,
                            fast_embed=fast_embed,
                        )
                    except Exception as exc:
                        logger.error(
                            "Unhandled filing %s %s: %s",
                            ticker,
                            filing.accession_number,
                            exc,
                            exc_info=True,
                        )
                        stats.filings_failed += 1

                save_resume_checkpoint(
                    RESUME_PATH,
                    {
                        "shard_offset": offset,
                        "last_universe_rank": universe_rank,
                        "last_ticker": ticker,
                        "filings_processed": stats.filings_processed,
                        "filings_skipped": stats.filings_skipped,
                        "filings_failed": stats.filings_failed,
                    },
                )
            except Exception as exc:
                logger.error(
                    "Company failed %s (universe #%s): %s",
                    ticker,
                    universe_rank,
                    exc,
                    exc_info=True,
                )
                continue

    elapsed_h = (time_module.monotonic() - started) / 3600.0
    summary = (
        f"Done in {elapsed_h:.2f}h — processed={stats.filings_processed} "
        f"skipped={stats.filings_skipped} failed={stats.filings_failed}"
    )
    logger.info(summary)
    print(summary)
    return 0 if stats.filings_failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Seed 2 years of 10-K/10-Q/8-K via FMP stable SEC filings API."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--top300", action="store_true")
    group.add_argument("--top1000", action="store_true")
    parser.add_argument("--offset", type=int, default=0, metavar="N")
    parser.add_argument("--limit", type=int, metavar="N")
    parser.add_argument(
        "--max-filings",
        type=int,
        metavar="N",
        help="Process at most N filings per company (testing)",
    )
    parser.add_argument(
        "--fast-embed",
        action="store_true",
        help="Voyage batch size 32 and 0.5s delay between batches",
    )
    return parser


async def main_async() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    setup_dual_logging(LOG_PATH)

    args = build_parser().parse_args()

    from config import settings

    if not (settings.fmp_api_key or os.getenv("FMP_API_KEY")):
        logger.error("FMP_API_KEY must be set")
        return 1
    if not os.getenv("VOYAGE_API_KEY"):
        logger.error("VOYAGE_API_KEY must be set")
        return 1

    universe = TOP_300_TICKERS if args.top300 else RUSSELL_1000_TICKERS[:1000]
    if args.offset < 0:
        logger.error("--offset must be >= 0")
        return 1
    if args.limit is not None and args.limit < 1:
        logger.error("--limit must be a positive integer")
        return 1
    if args.max_filings is not None and args.max_filings < 1:
        logger.error("--max-filings must be a positive integer")
        return 1

    try:
        return await run_seed(
            universe,
            offset=args.offset,
            limit=args.limit,
            max_filings=args.max_filings,
            fast_embed=args.fast_embed,
        )
    finally:
        await engine.dispose()


def main() -> None:
    try:
        sys.exit(asyncio.run(main_async()))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(130)


if __name__ == "__main__":
    main()
