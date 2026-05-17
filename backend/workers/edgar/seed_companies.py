"""
Seed the PostgreSQL companies table from SEC company_tickers.json.

Safe to run multiple times (upserts on ticker).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Final

import httpx
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company
from backend.workers.edgar.poller import SEC_TICKERS_URL, SEC_USER_AGENT

logger = logging.getLogger(__name__)

BATCH_SIZE: Final[int] = 500
PROGRESS_INTERVAL: Final[int] = 1000
DEFAULT_EXCHANGE: Final[str] = "unknown"
DEFAULT_BUILD_STATUS: Final[str] = "ready"


def parse_company_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse SEC company_tickers.json into rows for upsert."""
    rows: list[dict[str, Any]] = []
    seen_tickers: set[str] = set()

    for item in payload.values():
        if not isinstance(item, dict):
            continue

        ticker = str(item.get("ticker", "")).strip().upper()
        title = str(item.get("title", "")).strip()
        cik_raw = item.get("cik_str")

        if not ticker or cik_raw is None:
            continue

        if len(ticker) > 20:
            logger.warning("Skipping ticker longer than 20 chars: %s", ticker)
            continue

        if ticker in seen_tickers:
            logger.debug("Duplicate ticker in source data, keeping latest: %s", ticker)
        seen_tickers.add(ticker)

        cik_number = str(cik_raw).zfill(10)
        rows.append(
            {
                "ticker": ticker,
                "company_name": title[:255] if title else None,
                "cik_number": cik_number,
                "exchange": DEFAULT_EXCHANGE,
                "build_status": DEFAULT_BUILD_STATUS,
            }
        )

    return rows


async def download_company_tickers() -> dict[str, Any]:
    """Download SEC company_tickers.json with required User-Agent."""
    headers = {"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}
    async with httpx.AsyncClient(headers=headers, timeout=120.0) as client:
        response = await client.get(SEC_TICKERS_URL)
        response.raise_for_status()
        return response.json()


async def upsert_batch(session: Any, rows: list[dict[str, Any]]) -> None:
    """Upsert a batch of companies on unique ticker."""
    if not rows:
        return

    stmt = insert(Company).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Company.ticker],
        set_={
            "company_name": stmt.excluded.company_name,
            "cik_number": stmt.excluded.cik_number,
            "exchange": stmt.excluded.exchange,
            "build_status": stmt.excluded.build_status,
        },
    )
    await session.execute(stmt)


async def seed_companies() -> int:
    """Download SEC data and upsert all companies. Returns total rows processed."""
    print(f"Downloading SEC company tickers from {SEC_TICKERS_URL} ...")
    payload = await download_company_tickers()
    rows = parse_company_rows(payload)
    total = len(rows)
    print(f"Parsed {total:,} companies. Upserting into PostgreSQL ...\n")

    processed = 0
    for offset in range(0, total, BATCH_SIZE):
        batch = rows[offset : offset + BATCH_SIZE]
        async with AsyncSessionLocal() as session:
            await upsert_batch(session, batch)
            await session.commit()
        processed += len(batch)

        if processed % PROGRESS_INTERVAL == 0 or processed == total:
            print(f"  Progress: {processed:,} / {total:,} companies upserted")

    return processed


async def run() -> None:
    try:
        count = await seed_companies()
        print(f"\nDone. Total companies seeded: {count:,}")
    finally:
        await engine.dispose()


def main() -> None:
    """Entry point: python -m backend.workers.edgar.seed_companies"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    asyncio.run(run())


if __name__ == "__main__":
    main()
