"""
Earnings call transcript seed via Financial Modeling Prep batch API.

Run:
  python -m backend.workers.transcripts.seed_fmp_transcripts --top300 --fast-embed
  python -m backend.workers.transcripts.seed_fmp_transcripts --top300 --limit 1 --max-transcripts 2 --fast-embed
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import sys
import time as time_module
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

import httpx
from dotenv import load_dotenv
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Transcript
from backend.workers.edgar.seed_historical_docs import parse_filed_at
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
from backend.workers.transcripts.processor import process_transcript
from backend.workers.transcripts.scraper import (
    TranscriptData,
    _parse_quarter_year,
    _split_prepared_and_qa,
    clean_transcript_text,
    parse_speaker_turns,
    store_transcript,
)

logger = logging.getLogger(__name__)

_DEFAULT_LOG = Path("/home/ubuntu/fmp_transcripts.log")
_DEFAULT_RESUME = Path("/home/ubuntu/fmp_transcripts_resume.json")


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


LOG_PATH = _resolve_path("SEED_FMP_TRANSCRIPTS_LOG", _DEFAULT_LOG)
RESUME_PATH = _resolve_path("SEED_FMP_TRANSCRIPTS_RESUME", _DEFAULT_RESUME)

FAST_EMBED_BATCH_SIZE = 32
FAST_EMBED_BATCH_DELAY_SEC = 0.5
TRANSCRIPT_YEARS = (2024, 2025, 2026)


@dataclass
class RunStats:
    transcripts_stored: int = 0
    transcripts_skipped: int = 0
    transcripts_embedded: int = 0
    transcripts_failed: int = 0


async def transcript_exists_ticker_quarter(
    ticker: str,
    fiscal_quarter: Optional[str],
    fiscal_year: Optional[int],
) -> bool:
    if not fiscal_quarter or not fiscal_year:
        return False
    async with AsyncSessionLocal() as session:
        row = await session.scalar(
            select(Transcript.id)
            .where(
                Transcript.ticker == ticker.upper(),
                Transcript.fiscal_quarter == fiscal_quarter.upper(),
                Transcript.fiscal_year == fiscal_year,
            )
            .limit(1)
        )
        return row is not None


def _normalize_quarter(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if text.isdigit():
        n = int(text)
        if 1 <= n <= 4:
            return f"Q{n}"
    if re.fullmatch(r"Q[1-4]", text):
        return text
    return None


def _extract_transcript_text(row: dict[str, Any]) -> str:
    for key in ("content", "transcript", "text", "raw", "body"):
        val = row.get(key)
        if isinstance(val, str) and len(val.strip()) > 100:
            return val
    if isinstance(row.get("transcript"), list):
        parts = []
        for part in row["transcript"]:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                parts.append(str(part.get("content") or part.get("text") or ""))
        joined = "\n\n".join(p for p in parts if p.strip())
        if len(joined) > 100:
            return joined
    return ""


def _fmp_source_url(ticker: str, quarter: str, year: int) -> str:
    return f"fmp://transcript/{ticker.upper()}/{quarter}/{year}"


def parse_fmp_transcript_row(
    row: dict[str, Any],
    *,
    ticker: str,
    company_name: str,
    default_year: int,
) -> Optional[TranscriptData]:
    raw_text = _extract_transcript_text(row)
    if not raw_text:
        return None

    cleaned = clean_transcript_text(raw_text)
    if len(cleaned) < 800:
        return None

    quarter = _normalize_quarter(row.get("quarter") or row.get("period"))
    year_raw = row.get("year") or row.get("fiscalYear") or default_year
    try:
        fiscal_year = int(year_raw)
    except (TypeError, ValueError):
        fiscal_year = default_year

    if not quarter:
        quarter, fiscal_year = _parse_quarter_year(cleaned[:2000])
    if not quarter:
        quarter = "Q1"

    date_raw = row.get("date") or row.get("earningsDate") or row.get("filingDate") or ""
    earnings_date = parse_filed_at(str(date_raw))

    prepared, qa, split_at = _split_prepared_and_qa(cleaned)
    turns = parse_speaker_turns(cleaned, split_at)

    return TranscriptData(
        ticker=ticker.upper(),
        company_name=company_name,
        earnings_date=earnings_date,
        fiscal_quarter=quarter,
        fiscal_year=fiscal_year,
        call_type="quarterly",
        raw_text=cleaned,
        prepared_remarks=prepared,
        qa_section=qa,
        source="fmp",
        source_url=_fmp_source_url(ticker, quarter, fiscal_year),
        accession_number="",
        speaker_turns=turns,
    )


async def fetch_transcripts_for_ticker(
    fmp: FmpClient,
    ticker: str,
    company_name: str,
    *,
    max_transcripts: Optional[int] = None,
) -> list[TranscriptData]:
    collected: list[TranscriptData] = []
    try:
        rows = await fmp.stable_earning_call_transcripts(
            ticker,
            years=TRANSCRIPT_YEARS,
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (402, 403, 404):
            logger.warning("FMP transcripts unavailable for %s: %s", ticker, exc)
            return []
        raise

    for row in rows:
        year_raw = row.get("year")
        try:
            default_year = int(year_raw)
        except (TypeError, ValueError):
            default_year = datetime.now(timezone.utc).year
        data = parse_fmp_transcript_row(
            row,
            ticker=ticker,
            company_name=company_name,
            default_year=default_year,
        )
        if data:
            collected.append(data)

    collected.sort(
        key=lambda d: (
            d.fiscal_year or 0,
            int(str(d.fiscal_quarter or "Q0").lstrip("Q") or 0),
        ),
        reverse=True,
    )
    if max_transcripts is not None and max_transcripts > 0:
        collected = collected[:max_transcripts]
    return collected


async def run_seed(
    universe: list[str],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
    max_transcripts: int = 8,
    fast_embed: bool = False,
) -> int:
    all_companies = await load_companies_by_universe_rank(universe)
    companies = slice_companies_window(all_companies, offset=offset, limit=limit)

    resume = load_resume_checkpoint(RESUME_PATH)
    resume_rank = int(resume.get("last_universe_rank") or 0)
    resume_shard = int(resume.get("shard_offset") if resume.get("shard_offset") is not None else -1)
    if resume_shard == offset and resume_rank > offset:
        companies = [
            c
            for i, c in enumerate(all_companies, start=1)
            if i > resume_rank and i > offset
        ]
        companies = slice_companies_window(companies, offset=0, limit=limit)

    stats = RunStats()
    started = time_module.monotonic()
    voyage_batch_size = FAST_EMBED_BATCH_SIZE if fast_embed else None
    voyage_batch_delay = FAST_EMBED_BATCH_DELAY_SEC if fast_embed else None

    print(
        f"FMP transcript seed: {len(companies)} companies "
        f"(offset={offset}, limit={limit or 'none'}, max_transcripts={max_transcripts})\n"
    )

    if not companies:
        print("No companies in shard.\n")
        return 0

    async with FmpClient() as fmp:
        for idx, company in enumerate(companies, start=1):
            ticker = company.ticker.upper()
            name = company.company_name or ticker
            universe_rank = offset + idx

            try:
                items = await fetch_transcripts_for_ticker(
                    fmp,
                    ticker,
                    name,
                    max_transcripts=max_transcripts,
                )

                stored_ids: list[UUID] = []
                for data in items:
                    if await transcript_exists_ticker_quarter(
                        data.ticker,
                        data.fiscal_quarter,
                        data.fiscal_year,
                    ):
                        stats.transcripts_skipped += 1
                        continue
                    try:
                        tid = await store_transcript(data)
                        if tid:
                            stored_ids.append(tid)
                            stats.transcripts_stored += 1
                    except Exception as exc:
                        logger.error(
                            "Store transcript failed %s %s %s: %s",
                            ticker,
                            data.fiscal_quarter,
                            data.fiscal_year,
                            exc,
                            exc_info=True,
                        )
                        stats.transcripts_failed += 1

                for tid in stored_ids:
                    try:
                        proc = await process_transcript(
                            tid,
                            voyage_batch_size=voyage_batch_size,
                            voyage_batch_delay_sec=voyage_batch_delay,
                        )
                        if proc.get("success"):
                            stats.transcripts_embedded += 1
                        else:
                            stats.transcripts_failed += 1
                    except Exception as exc:
                        logger.error(
                            "Embed transcript %s failed: %s", tid, exc, exc_info=True
                        )
                        stats.transcripts_failed += 1

                log_company_progress(
                    label="FMP transcripts",
                    idx=idx,
                    total=len(companies),
                    universe_rank=universe_rank,
                    ticker=ticker,
                    extra=(
                        f"stored={stats.transcripts_stored} "
                        f"skipped={stats.transcripts_skipped} "
                        f"embedded={stats.transcripts_embedded}"
                    ),
                )

                save_resume_checkpoint(
                    RESUME_PATH,
                    {
                        "shard_offset": offset,
                        "last_universe_rank": universe_rank,
                        "last_ticker": ticker,
                        "transcripts_stored": stats.transcripts_stored,
                        "transcripts_skipped": stats.transcripts_skipped,
                        "transcripts_embedded": stats.transcripts_embedded,
                        "transcripts_failed": stats.transcripts_failed,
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
        f"Done in {elapsed_h:.2f}h — stored={stats.transcripts_stored} "
        f"skipped={stats.transcripts_skipped} embedded={stats.transcripts_embedded} "
        f"failed={stats.transcripts_failed}"
    )
    logger.info(summary)
    print(summary)
    return 0 if stats.transcripts_failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Seed earnings transcripts via FMP stable earning-call-transcript API."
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
        help="Max transcripts per company (default: 8; use 2 for smoke tests)",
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
        return 1
    if args.limit is not None and args.limit < 1:
        return 1
    if args.max_transcripts < 1:
        return 1

    from backend.app.init_db import ensure_schema_updates

    await ensure_schema_updates()

    try:
        return await run_seed(
            universe,
            offset=args.offset,
            limit=args.limit,
            max_transcripts=args.max_transcripts,
            fast_embed=args.fast_embed,
        )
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
