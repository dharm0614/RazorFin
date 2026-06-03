"""Weekly re-enrichment for companies in active subscriber portfolios or watchlists."""

from __future__ import annotations

import asyncio
import logging

from backend.services.company_enrichment import enrich_company_completely
from backend.workers.subscriber_tickers import get_active_subscriber_tickers

logger = logging.getLogger(__name__)

BATCH_SIZE = 3
BATCH_DELAY_SEC = 2.0


async def refresh_active_portfolio_companies() -> None:
    """
    Runs weekly. Re-enriches all companies currently in any subscriber
    portfolio or watchlist to keep financial metrics, analyst estimates,
    price targets, and institutional ownership current.
    """
    tickers = await get_active_subscriber_tickers()

    logger.info(
        "Weekly refresh: enriching %s active portfolio/watchlist companies",
        len(tickers),
    )

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i : i + BATCH_SIZE]
        results = await asyncio.gather(
            *[enrich_company_completely(t) for t in batch],
            return_exceptions=True,
        )
        for ticker, result in zip(batch, results):
            if isinstance(result, Exception):
                logger.error("Weekly enrichment failed for %s: %s", ticker, result)
        if i + BATCH_SIZE < len(tickers):
            await asyncio.sleep(BATCH_DELAY_SEC)

    logger.info("Weekly refresh complete for %s companies", len(tickers))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(refresh_active_portfolio_companies())
