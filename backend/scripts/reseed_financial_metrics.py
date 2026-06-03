"""Re-seed financial_metrics for filing tickers missing quarterly/annual statement data."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import text

from backend.app.database import engine
from backend.services.company_enrichment import fetch_financial_statements

logger = logging.getLogger(__name__)

BATCH_SIZE = 3
BATCH_DELAY_SEC = 1.5


async def main() -> None:
    async with engine.connect() as conn:
        result = await conn.execute(
            text(
                """
                SELECT DISTINCT f.ticker
                FROM filings f
                WHERE f.ticker NOT IN (
                    SELECT DISTINCT ticker FROM financial_metrics
                )
                ORDER BY f.ticker
                """
            )
        )
        missing_tickers = [row[0] for row in result.fetchall() if row[0]]

    total = len(missing_tickers)
    logger.info("Found %s tickers missing financial_metrics", total)
    if missing_tickers:
        logger.info("First 10: %s", missing_tickers[:10])

    total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE if total else 0

    for i in range(0, total, BATCH_SIZE):
        batch = missing_tickers[i : i + BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1
        logger.info(
            "Processing batch %s/%s: %s",
            batch_num,
            total_batches,
            batch,
        )
        results = await asyncio.gather(
            *[fetch_financial_statements(t) for t in batch],
            return_exceptions=True,
        )
        for ticker, result in zip(batch, results):
            if isinstance(result, Exception):
                logger.warning(
                    "Financial metrics failed for %s: %s", ticker, result
                )

        if i + BATCH_SIZE < total:
            await asyncio.sleep(BATCH_DELAY_SEC)

        if i > 0 and i % 30 == 0:
            logger.info(
                "Progress: %s/%s missing tickers processed", i, total
            )

    logger.info("Financial metrics re-seed complete")
    await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
