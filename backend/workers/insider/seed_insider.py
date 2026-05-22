"""
Historical Form 4 insider transaction seed (2 years) via SEC EFTS.

Run:
  python -m backend.workers.insider.seed_insider --top300
  python -m backend.workers.insider.seed_insider --top1000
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
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, InsiderTransaction
from backend.workers.edgar.poller import SEC_USER_AGENT, SecRateLimiter, fetch_with_retry
from backend.workers.edgar.seed_historical_docs import (
    download_primary_document,
    normalize_accession,
    parse_filed_at,
)
from backend.workers.edgar.top_companies import RUSSELL_1000_TICKERS, TOP_300_TICKERS
from backend.workers.insider.monitor import (
    Form4Transaction,
    _cluster_buy_count,
    _months_since_last_purchase,
    parse_form4,
    score_insider_transaction,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_LOG = Path("/home/ubuntu/insider.log")
LOG_PATH = Path(os.getenv("SEED_INSIDER_LOG", _DEFAULT_LOG))


def _resolve_log_path() -> Path:
    if LOG_PATH.parent.exists() or LOG_PATH.parent == Path("/home/ubuntu"):
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            return LOG_PATH
        except OSError:
            pass
    fallback = PROJECT_ROOT / "logs" / "insider.log"
    fallback.parent.mkdir(parents=True, exist_ok=True)
    return fallback
EFTS_BASE = "https://efts.sec.gov/LATEST/search-index"
EFTS_FORMS = "4"
EDGAR_SLEEP_SEC = 0.5
PROGRESS_EVERY_N = 50
EFTS_PAGE_SIZE = 100
YEARS_LOOKBACK = 2


@dataclass(frozen=True, slots=True)
class EftsForm4:
    accession_number: str
    accession_dashed: str
    filed_at: Optional[datetime]
    cik: str
    hit_id: str = ""


@dataclass
class RunStats:
    transactions_stored: int = 0
    transactions_skipped: int = 0
    transactions_failed: int = 0
    cumulative: int = 0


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


def _significance_rank(level: str) -> int:
    return {"high": 3, "medium": 2, "low": 1}.get(level, 0)


def dedupe_form4_hits(hits: list[dict[str, Any]], company_cik: str) -> list[EftsForm4]:
    cik_digits = "".join(ch for ch in company_cik if ch.isdigit()).lstrip("0") or "0"
    best: dict[str, tuple[int, EftsForm4]] = {}

    for hit in hits:
        source = hit.get("_source") or {}
        ciks = source.get("ciks") or []
        if ciks and cik_digits not in {
            "".join(ch for ch in str(c) if ch.isdigit()).lstrip("0") or "0" for c in ciks
        }:
            continue

        form = str(source.get("form") or "").upper()
        if not form.startswith("4"):
            continue

        adsh = str(source.get("adsh") or "").strip()
        if not adsh:
            continue

        accession_nodash = normalize_accession(adsh)
        filed_at = parse_filed_at(str(source.get("file_date") or ""))
        try:
            seq = int(source.get("sequence") or 99)
        except (TypeError, ValueError):
            seq = 99

        hit_id = str(hit.get("_id") or "")
        candidate = EftsForm4(
            accession_number=accession_nodash,
            accession_dashed=adsh if "-" in adsh else accession_nodash,
            filed_at=filed_at,
            cik=company_cik,
            hit_id=hit_id,
        )
        prev = best.get(accession_nodash)
        if prev is None or seq < prev[0]:
            best[accession_nodash] = (seq, candidate)

    return [row[1] for row in best.values()]


def build_efts_url(
    ticker: str,
    *,
    start_dt: str,
    end_dt: str,
    from_offset: int,
    size: int,
) -> str:
    return (
        f"{EFTS_BASE}?q={quote(ticker)}"
        f"&dateRange=custom"
        f"&startdt={start_dt}"
        f"&enddt={end_dt}"
        f"&forms={quote(EFTS_FORMS)}"
        f"&from={from_offset}"
        f"&size={size}"
    )


class SecClient:
    def __init__(self) -> None:
        self._limiter = SecRateLimiter(max_per_second=2.0)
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

    async def get_json(self, url: str) -> dict[str, Any]:
        assert self._client is not None
        await self._limiter.acquire()
        response = await self._client.get(url, follow_redirects=True)
        await asyncio.sleep(EDGAR_SLEEP_SEC)
        response.raise_for_status()
        return response.json()

    async def get_text(self, url: str) -> str:
        assert self._client is not None
        text = await fetch_with_retry(self._client, self._limiter, url)
        await asyncio.sleep(EDGAR_SLEEP_SEC)
        return text


async def fetch_efts_form4(sec: SecClient, ticker: str, cik: str) -> list[EftsForm4]:
    end_dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    start_dt = (
        datetime.now(timezone.utc) - timedelta(days=365 * YEARS_LOOKBACK)
    ).strftime("%Y-%m-%d")

    all_hits: list[dict[str, Any]] = []
    offset = 0
    total = None

    while True:
        url = build_efts_url(
            ticker,
            start_dt=start_dt,
            end_dt=end_dt,
            from_offset=offset,
            size=EFTS_PAGE_SIZE,
        )
        try:
            payload = await sec.get_json(url)
        except Exception as exc:
            logger.error("EFTS Form 4 search failed for %s: %s", ticker, exc)
            break

        hits_block = payload.get("hits") or {}
        if total is None:
            total_meta = hits_block.get("total") or {}
            total = int(total_meta.get("value") or 0)

        page_hits = hits_block.get("hits") or []
        if not page_hits:
            break

        all_hits.extend(page_hits)
        offset += len(page_hits)
        if offset >= total or len(page_hits) < EFTS_PAGE_SIZE:
            break

    return dedupe_form4_hits(all_hits, cik)


async def load_companies_ordered(universe: list[str]) -> list[Company]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company).where(
                Company.ticker.in_([t.upper() for t in universe]),
                Company.cik_number.isnot(None),
            )
        )
        by_ticker = {c.ticker.upper(): c for c in result.scalars().all()}

    return [by_ticker[s.upper()] for s in universe if s.upper() in by_ticker]


async def insider_accession_exists(accession_number: str) -> bool:
    async with AsyncSessionLocal() as session:
        row = await session.scalar(
            select(InsiderTransaction.id)
            .where(InsiderTransaction.form4_accession_number == accession_number)
            .limit(1)
        )
        return row is not None


async def store_insider_transaction(
    parsed: Form4Transaction,
    significance: str,
    summary: str,
) -> bool:
    stmt = (
        insert(InsiderTransaction)
        .values(
            ticker=parsed.ticker,
            filer_name=parsed.filer_name,
            filer_title=parsed.filer_title,
            transaction_type=parsed.transaction_type,
            shares_amount=parsed.shares_amount,
            price_per_share=parsed.price_per_share,
            total_value=parsed.total_value,
            transaction_date=parsed.transaction_date,
            ownership_type=parsed.ownership_type,
            post_transaction_shares=parsed.post_transaction_shares,
            significance=significance,
            summary=summary,
            form4_accession_number=parsed.form4_accession_number,
        )
        .on_conflict_do_nothing(index_elements=[InsiderTransaction.form4_accession_number])
        .returning(InsiderTransaction.id)
    )
    async with AsyncSessionLocal() as session:
        result = await session.execute(stmt)
        row = result.first()
        await session.commit()
        return row is not None


def log_progress(ticker: str, stats: RunStats) -> None:
    msg = (
        f"[progress] cumulative={stats.cumulative} "
        f"stored={stats.transactions_stored} skipped={stats.transactions_skipped} "
        f"failed={stats.transactions_failed} last_ticker={ticker}"
    )
    logger.info(msg)
    print(msg, flush=True)


async def pick_best_transaction(
    parsed_list: list[Form4Transaction],
) -> tuple[Form4Transaction, str, str]:
    best: Optional[tuple[Form4Transaction, str, str, int]] = None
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
        rank = _significance_rank(significance)
        if best is None or rank > best[3]:
            best = (parsed, significance, summary, rank)
    assert best is not None
    return best[0], best[1], best[2]


async def process_one_form4(
    sec: SecClient,
    company: Company,
    form4: EftsForm4,
    stats: RunStats,
) -> None:
    ticker = company.ticker.upper()
    cik = company.cik_number or form4.cik
    accession = form4.accession_number

    if await insider_accession_exists(accession):
        stats.transactions_skipped += 1
        stats.cumulative += 1
        return

    try:
        raw_xml = await download_primary_document(
            sec.get_text,
            sec.get_json,
            cik,
            form4.accession_number,
            "4",
            hit_id=form4.hit_id or None,
        )
    except Exception as exc:
        logger.error(
            "Form 4 download failed %s %s: %s",
            ticker,
            accession,
            exc,
            exc_info=True,
        )
        stats.transactions_failed += 1
        stats.cumulative += 1
        return

    if not raw_xml or len(raw_xml.strip()) < 50:
        logger.warning("Empty Form 4 XML %s %s", ticker, accession)
        stats.transactions_failed += 1
        stats.cumulative += 1
        return

    try:
        parsed_list = parse_form4(raw_xml, ticker, accession)
        if not parsed_list:
            stats.transactions_failed += 1
            stats.cumulative += 1
            return

        parsed, significance, summary = await pick_best_transaction(parsed_list)
        inserted = await store_insider_transaction(parsed, significance, summary)
        if inserted:
            stats.transactions_stored += 1
        else:
            stats.transactions_skipped += 1
    except Exception as exc:
        logger.error(
            "Form 4 parse/store failed %s %s: %s",
            ticker,
            accession,
            exc,
            exc_info=True,
        )
        stats.transactions_failed += 1

    stats.cumulative += 1
    if stats.cumulative % PROGRESS_EVERY_N == 0:
        log_progress(ticker, stats)


async def run_seed(
    universe: list[str],
    *,
    limit: Optional[int] = None,
    max_form4: Optional[int] = None,
) -> int:
    companies = await load_companies_ordered(universe)
    if limit is not None and limit > 0:
        companies = companies[:limit]
    logger.info("Insider seed: %s companies", len(companies))
    print(f"Insider seed: {len(companies)} companies\n")

    stats = RunStats()
    started = time_module.monotonic()

    async with SecClient() as sec:
        for idx, company in enumerate(companies, start=1):
            ticker = company.ticker.upper()
            cik = company.cik_number or ""
            logger.info("Company %s/%s: %s", idx, len(companies), ticker)

            try:
                form4_list = await fetch_efts_form4(sec, ticker, cik)
            except Exception as exc:
                logger.error("EFTS listing failed for %s: %s", ticker, exc, exc_info=True)
                continue

            if max_form4 is not None and max_form4 > 0:
                form4_list = form4_list[:max_form4]
            for form4 in form4_list:
                try:
                    await process_one_form4(sec, company, form4, stats)
                except Exception as exc:
                    logger.error(
                        "Unhandled Form 4 %s %s: %s",
                        ticker,
                        form4.accession_number,
                        exc,
                        exc_info=True,
                    )
                    stats.transactions_failed += 1
                    stats.cumulative += 1

    elapsed_h = (time_module.monotonic() - started) / 3600.0
    summary = (
        f"Done in {elapsed_h:.2f}h — stored={stats.transactions_stored} "
        f"skipped={stats.transactions_skipped} failed={stats.transactions_failed}"
    )
    logger.info(summary)
    print(summary)
    return 0 if stats.transactions_failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Seed 2 years of Form 4 insider data.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--top300", action="store_true")
    group.add_argument("--top1000", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        metavar="N",
        help="Process only the first N companies (for testing), then stop",
    )
    parser.add_argument(
        "--max-form4",
        type=int,
        metavar="N",
        help="Process at most N Form 4 filings per company (for testing; default: all)",
    )
    return parser


async def main_async() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    setup_logging()
    args = build_parser().parse_args()
    universe = TOP_300_TICKERS if args.top300 else RUSSELL_1000_TICKERS[:1000]
    if args.limit is not None and args.limit < 1:
        logger.error("--limit must be a positive integer")
        return 1
    if args.max_form4 is not None and args.max_form4 < 1:
        logger.error("--max-form4 must be a positive integer")
        return 1
    try:
        return await run_seed(
            universe,
            limit=args.limit,
            max_form4=args.max_form4,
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
