"""
Historical Motley Fool transcript seed for Russell 1000 (or all companies in DB).

Run: python -m backend.workers.transcripts.seed_transcripts
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from sqlalchemy import select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Transcript
from backend.workers.transcripts.processor import process_transcript
from backend.workers.transcripts.scraper import REQUEST_DELAY_SEC, scrape_historical_transcripts

logger = logging.getLogger(__name__)

BATCH_SIZE = 10
BATCH_PAUSE_SEC = 3.0
PROGRESS_EVERY = 50
ESTIMATED_COST_PER_COMPANY_USD = 0.02
ESTIMATED_SECONDS_PER_COMPANY = 25


async def load_russell_tickers(limit: int = 1000) -> list[str]:
    """Load up to *limit* tickers from companies table (proxy for Russell 1000)."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company.ticker)
            .where(~Company.ticker.like("CIK%"))
            .order_by(Company.ticker)
            .limit(limit)
        )
        return [row[0].upper() for row in result.all()]


async def process_pending_transcripts() -> int:
    processed = 0
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Transcript).where(Transcript.processing_status == "pending")
        )
        pending = list(result.scalars().all())

    for transcript in pending:
        try:
            proc = await process_transcript(transcript.id)
            if proc.get("success"):
                processed += 1
        except Exception as exc:
            logger.error("Process transcript %s failed: %s", transcript.id, exc)
    return processed


async def run_seed() -> dict[str, Any]:
    tickers = await load_russell_tickers(1000)
    total = len(tickers)
    est_hours = (total * ESTIMATED_SECONDS_PER_COMPANY) / 3600
    est_cost = total * ESTIMATED_COST_PER_COMPANY_USD

    print("=" * 60)
    print("RazorFin historical transcript seed")
    print("=" * 60)
    print(f"  Companies:           {total}")
    print(f"  Batch size:          {BATCH_SIZE}")
    print(f"  Est. runtime:        {est_hours:.1f} hours")
    print(f"  Est. embedding cost: ${est_cost:,.2f} (Voyage + Pinecone)")
    print("=" * 60)

    started = time.monotonic()
    scraped_total = 0

    for batch_start in range(0, total, BATCH_SIZE):
        batch = tickers[batch_start : batch_start + BATCH_SIZE]
        tasks = [scrape_historical_transcripts([t]) for t in batch]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for ticker, result in zip(batch, results):
            if isinstance(result, dict):
                scraped_total += result.get(ticker, 0)
            else:
                logger.error("Batch scrape error %s: %s", ticker, result)

        done = min(batch_start + BATCH_SIZE, total)
        if done % PROGRESS_EVERY == 0 or done == total:
            elapsed = time.monotonic() - started
            print(f"  Progress: {done}/{total} companies ({elapsed/60:.1f} min)")

        if batch_start + BATCH_SIZE < total:
            await asyncio.sleep(BATCH_PAUSE_SEC)

    print("Embedding pending transcripts...")
    embedded = await process_pending_transcripts()

    elapsed = time.monotonic() - started
    summary = {
        "companies": total,
        "transcripts_scraped": scraped_total,
        "transcripts_embedded": embedded,
        "elapsed_minutes": elapsed / 60,
    }
    print("Seed complete:", summary)
    return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_seed())
    asyncio.run(engine.dispose())


if __name__ == "__main__":
    main()
