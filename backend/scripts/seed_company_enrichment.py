"""Bulk-enrich all tickers that have filings with complete FMP financial data."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import text

from backend.app.database import engine
from backend.services.company_enrichment import enrich_company_completely

logger = logging.getLogger(__name__)

BATCH_SIZE = 10
BATCH_DELAY_SEC = 1.0


async def main() -> None:
    async with engine.connect() as conn:
        result = await conn.execute(
            text(
                """
                SELECT DISTINCT ticker FROM filings
                UNION
                SELECT DISTINCT ticker FROM companies
                ORDER BY ticker
                """
            )
        )
        tickers = [row[0] for row in result.fetchall() if row[0]]

    logger.info("Enriching %s companies", len(tickers))

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i : i + BATCH_SIZE]
        logger.info("Processing batch %s: %s", i // BATCH_SIZE + 1, batch)
        await asyncio.gather(
            *[enrich_company_completely(t) for t in batch],
            return_exceptions=True,
        )
        if i + BATCH_SIZE < len(tickers):
            await asyncio.sleep(BATCH_DELAY_SEC)

    logger.info("Complete enrichment seed finished")
    await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
