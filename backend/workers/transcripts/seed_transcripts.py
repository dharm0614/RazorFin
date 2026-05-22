"""
Historical earnings transcript seed via SEC EDGAR 8-K exhibits.

Run:
  python -m backend.workers.transcripts.seed_transcripts --top300 --fast-embed
  python -m backend.workers.transcripts.seed_transcripts --top300 --limit 1 --max-transcripts 2
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import time as time_module
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Transcript
from backend.workers.edgar.top_companies import RUSSELL_1000_TICKERS, TOP_300_TICKERS
from backend.workers.transcripts.processor import process_transcript

FAST_EMBED_BATCH_SIZE = 32
FAST_EMBED_BATCH_DELAY_SEC = 0.5
from backend.workers.transcripts.scraper import scrape_company_transcripts

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_LOG = Path("/home/ubuntu/transcripts.log")
LOG_PATH = Path(os.getenv("SEED_TRANSCRIPTS_LOG", _DEFAULT_LOG))


def _resolve_log_path() -> Path:
    if LOG_PATH.parent.exists() or LOG_PATH.parent == Path("/home/ubuntu"):
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            return LOG_PATH
        except OSError:
            pass
    fallback = PROJECT_ROOT / "logs" / "transcripts.log"
    fallback.parent.mkdir(parents=True, exist_ok=True)
    return fallback


def setup_logging() -> None:
    log_file = _resolve_log_path()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    for handler in (
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ):
        handler.setFormatter(fmt)
        root.addHandler(handler)


async def load_companies_ordered(universe: list[str]) -> list[Company]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company).where(
                Company.ticker.in_([t.upper() for t in universe]),
                Company.cik_number.isnot(None),
                Company.company_name.isnot(None),
            )
        )
        by_ticker = {c.ticker.upper(): c for c in result.scalars().all()}

    ordered: list[Company] = []
    for symbol in universe:
        company = by_ticker.get(symbol.upper())
        if company:
            ordered.append(company)
    return ordered


def slice_companies_window(
    companies: list[Company],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
) -> list[Company]:
    if offset >= len(companies):
        return []
    end = offset + limit if limit is not None else None
    return companies[offset:end]


async def process_pending_for_tickers(
    tickers: list[str],
    *,
    fast_embed: bool = False,
) -> int:
    voyage_batch_size = FAST_EMBED_BATCH_SIZE if fast_embed else None
    voyage_batch_delay = FAST_EMBED_BATCH_DELAY_SEC if fast_embed else None
    processed = 0

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Transcript).where(
                Transcript.ticker.in_([t.upper() for t in tickers]),
                Transcript.processing_status == "pending",
            )
        )
        pending = list(result.scalars().all())

    for transcript in pending:
        try:
            proc = await process_transcript(
                transcript.id,
                voyage_batch_size=voyage_batch_size,
                voyage_batch_delay_sec=voyage_batch_delay,
            )
            if proc.get("success"):
                processed += 1
        except Exception as exc:
            logger.error("Embed transcript %s failed: %s", transcript.id, exc)
    return processed


async def run_seed(
    universe: list[str],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
    max_transcripts: int = 8,
    fast_embed: bool = False,
) -> dict[str, Any]:
    all_companies = await load_companies_ordered(universe)
    companies = slice_companies_window(all_companies, offset=offset, limit=limit)
    tickers = [c.ticker.upper() for c in companies]

    embed_mode = "fast-embed" if fast_embed else "default-embed"
    print(
        f"Transcript seed: {len(companies)} companies "
        f"(offset={offset}, limit={limit or 'none'}, max_transcripts={max_transcripts}, "
        f"{embed_mode})\n"
    )

    if not companies:
        print("No companies in shard.\n")
        return {"companies": 0, "scraped": 0, "embedded": 0}

    started = time_module.monotonic()
    scraped_total = 0
    embedded_total = 0

    for idx, company in enumerate(companies, start=1):
        ticker = company.ticker.upper()
        logger.info(
            "Company %s/%s (universe #%s): %s",
            idx,
            len(companies),
            offset + idx,
            ticker,
        )
        count = await scrape_company_transcripts(
            ticker=ticker,
            company_name=company.company_name or ticker,
            cik=company.cik_number or "",
            max_transcripts=max_transcripts,
        )
        scraped_total += count
        logger.info("Stored %s transcript(s) for %s", count, ticker)

        if count > 0:
            embedded = await process_pending_for_tickers([ticker], fast_embed=fast_embed)
            embedded_total += embedded
            logger.info("Embedded %s transcript(s) for %s", embedded, ticker)
    elapsed_min = (time_module.monotonic() - started) / 60.0
    summary = {
        "companies": len(companies),
        "transcripts_scraped": scraped_total,
        "transcripts_embedded": embedded_total,
        "elapsed_minutes": elapsed_min,
    }
    logger.info("Transcript seed complete: %s", summary)
    print("Seed complete:", summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Seed earnings transcripts from SEC EDGAR 8-K EX-99 exhibits."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--top300", action="store_true")
    group.add_argument("--top1000", action="store_true")
    parser.add_argument("--offset", type=int, default=0, metavar="N")
    parser.add_argument("--limit", type=int, metavar="N")
    parser.add_argument(
        "--max-transcripts",
        type=int,
        default=8,
        metavar="N",
        help="Max exhibit transcripts per company (default: 8)",
    )
    parser.add_argument(
        "--fast-embed",
        action="store_true",
        help="Use larger Voyage batches and shorter delay (seed only)",
    )
    return parser


async def main_async() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    setup_logging()

    if not os.getenv("VOYAGE_API_KEY"):
        logger.error("VOYAGE_API_KEY must be set")
        return 1

    args = build_parser().parse_args()
    if args.offset < 0:
        logger.error("--offset must be >= 0")
        return 1
    if args.limit is not None and args.limit < 1:
        logger.error("--limit must be a positive integer")
        return 1
    if args.max_transcripts < 1:
        logger.error("--max-transcripts must be a positive integer")
        return 1

    universe = TOP_300_TICKERS if args.top300 else RUSSELL_1000_TICKERS[:1000]

    # Apply schema updates if needed
    from backend.app.init_db import ensure_schema_updates

    await ensure_schema_updates()

    try:
        await run_seed(
            universe,
            offset=args.offset,
            limit=args.limit,
            max_transcripts=args.max_transcripts,
            fast_embed=args.fast_embed,
        )
        return 0
    finally:
        await engine.dispose()


def main() -> None:
    try:
        sys.exit(asyncio.run(main_async()))
    except KeyboardInterrupt:
        logger.info("Interrupted")
        sys.exit(130)


if __name__ == "__main__":
    main()
