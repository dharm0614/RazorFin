"""
Seed historical SEC filings (including 20-F and 6-K) for popular foreign ADRs.

Run on Lambda:
  python -m backend.scripts.seed_foreign_stocks

Resume-friendly; logs to logs/foreign_seed.log by default.
"""

from __future__ import annotations

import asyncio
import logging
import sys
import time as time_module
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company
from backend.workers.edgar.seed_fmp import (
    RunStats,
    fetch_fmp_filings_last_two_years,
    process_one_filing,
)
from backend.workers.fmp.client import FmpClient
from sqlalchemy import select


async def _ensure_company(ticker: str) -> Company:
    symbol = ticker.upper()
    async with AsyncSessionLocal() as session:
        company = await session.scalar(select(Company).where(Company.ticker == symbol))
        if company is None:
            company = Company(
                ticker=symbol,
                company_name=symbol,
                build_status="building",
                data_status="fetching",
            )
            session.add(company)
            await session.commit()
            await session.refresh(company)
        return company

logger = logging.getLogger(__name__)

FOREIGN_TICKERS: tuple[str, ...] = (
    "ASML", "TSM", "NVO", "SHOP", "SE", "BABA", "BIDU", "JD", "PDD", "LI",
    "NIO", "XPEV", "SAP", "TM", "HMC", "SONY", "SNY", "AZN", "GSK", "ULVR",
    "RIO", "BHP", "BP", "SHEL", "TOT", "HSBC", "UBS", "DB", "SAN", "BBVA",
    "ING", "ABB", "TCEHY", "NTES", "WB", "BILI", "IQ", "TME", "VIPS", "MELI",
    "GRAB", "DDOG", "NET", "ZM", "SNOW", "PLTR", "AFRM", "UPST", "COIN",
)

LOG_PATH = PROJECT_ROOT / "logs" / "foreign_seed.log"


def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(sh)
    root.addHandler(fh)


async def _mark_foreign_filer(ticker: str) -> None:
    async with AsyncSessionLocal() as session:
        company = await session.scalar(select(Company).where(Company.ticker == ticker))
        if company:
            company.is_foreign_filer = True
            await session.commit()


async def seed_ticker(ticker: str) -> tuple[int, int]:
    symbol = ticker.upper()
    company = await _ensure_company(symbol)
    stats = RunStats()
    processed = 0

    async with FmpClient() as fmp:
        filings = await fetch_fmp_filings_last_two_years(fmp, symbol)
        for filing in filings:
            before = stats.filings_processed
            try:
                await process_one_filing(company, filing, stats, fast_embed=True)
                if stats.filings_processed > before:
                    processed += 1
                    if filing.filing_type in ("20-F", "6-K"):
                        await _mark_foreign_filer(symbol)
            except Exception as exc:
                logger.error("Failed %s %s: %s", symbol, filing.accession_number, exc)
                stats.filings_failed += 1

    async with AsyncSessionLocal() as session:
        row = await session.scalar(select(Company).where(Company.ticker == symbol))
        if row:
            row.data_status = "complete" if stats.filings_processed >= 1 else "unavailable"
            row.build_status = "ready" if stats.filings_processed >= 1 else row.build_status
            await session.commit()

    return len(filings), processed


async def main() -> None:
    setup_logging()
    logger.info("Starting foreign stock seed for %s tickers", len(FOREIGN_TICKERS))
    started = time_module.monotonic()
    total_found = 0
    total_processed = 0

    for i, ticker in enumerate(FOREIGN_TICKERS, 1):
        logger.info("[%s/%s] Seeding %s", i, len(FOREIGN_TICKERS), ticker)
        try:
            found, processed = await seed_ticker(ticker)
            total_found += found
            total_processed += processed
            logger.info("Done %s — found=%s processed=%s", ticker, found, processed)
        except Exception as exc:
            logger.exception("Seed failed for %s: %s", ticker, exc)

    elapsed = time_module.monotonic() - started
    logger.info(
        "Foreign seed complete — tickers=%s filings_found=%s filings_processed=%s elapsed=%.1fs",
        len(FOREIGN_TICKERS),
        total_found,
        total_processed,
        elapsed,
    )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
