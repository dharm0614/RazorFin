"""
Integration test: SEC EDGAR poller → PostgreSQL → Redis.

Runs one poll cycle (same code path as ``python -m backend.workers.edgar.poller --once``)
and verifies the full ingestion pipeline.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from uuid import UUID

from arq.connections import RedisSettings, create_pool
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Filing
from backend.app.redis_client import FILING_PROCESSING_QUEUE, REDIS_URL
from backend.workers.edgar.poller import run_once

# Ingest at most one new filing so this test finishes quickly.
os.environ["RAZORFIN_POLL_MAX_NEW"] = "1"


async def verify_postgres(filing_id: str, accession: str) -> tuple[bool, str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Filing).where(Filing.id == UUID(filing_id))
        )
        filing = result.scalar_one_or_none()

    if filing is None:
        return False, f"No filing row found for id={filing_id}"

    if filing.accession_number != accession:
        return (
            False,
            f"Accession mismatch: expected {accession}, got {filing.accession_number}",
        )

    if filing.processing_status != "pending":
        return (
            False,
            f"Expected processing_status='pending', got {filing.processing_status!r}",
        )

    if not filing.raw_text:
        return False, "raw_text column is empty"

    return (
        True,
        f"Filing stored (id={filing_id}, ticker={filing.ticker}, "
        f"status=pending, raw_text={len(filing.raw_text):,} chars)",
    )


async def verify_redis_job(filing_id: str, ticker: str) -> tuple[bool, str]:
    pool = await create_pool(RedisSettings.from_dsn(REDIS_URL))
    try:
        jobs = await pool.queued_jobs(queue_name=FILING_PROCESSING_QUEUE)
        for job in jobs:
            if job.function != "process_filing":
                continue
            if len(job.args) < 2:
                continue
            if str(job.args[0]) == filing_id and str(job.args[1]) == ticker:
                return (
                    True,
                    f"Job queued on {FILING_PROCESSING_QUEUE!r} "
                    f"(process_filing, {filing_id}, {ticker})",
                )
        return (
            False,
            f"No process_filing job found for filing_id={filing_id} on "
            f"{FILING_PROCESSING_QUEUE!r} ({len(jobs)} job(s) in queue)",
        )
    finally:
        await pool.aclose()


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    print("=" * 60)
    print("RazorFin EDGAR poller integration test")
    print("=" * 60)
    print("\nRunning one poll cycle (--once, max 1 new filing)...\n")

    result = await run_once()

    checks: list[tuple[str, bool, str]] = []

    detected = len(result.newly_ingested) >= 1
    checks.append(
        (
            "SEC feed → new filing detected",
            detected,
            f"{len(result.newly_ingested)} newly ingested "
            f"({result.feed_entries_found} entries in feeds, "
            f"{result.skipped_existing} skipped as existing)",
        )
    )

    if not detected:
        print("\n" + "=" * 60)
        print("TEST FAILED")
        print("=" * 60)
        for name, ok, detail in checks:
            symbol = "✓" if ok else "✗"
            print(f"  {symbol} {name}: {detail}")
        print(
            "\nAll feed filings may already exist in PostgreSQL. "
            "Clear filings table or use a fresh database to re-test ingestion."
        )
        sys.exit(1)

    filing = result.newly_ingested[0]
    filing_id = str(filing.filing_id)

    pg_ok, pg_detail = await verify_postgres(filing_id, filing.accession_number)
    checks.append(("PostgreSQL storage", pg_ok, pg_detail))

    redis_ok, redis_detail = await verify_redis_job(filing_id, filing.ticker)
    checks.append(("Redis job queue", redis_ok, redis_detail))

    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    print(f"\n  Poll cycle: {result.feed_entries_found} feed entries, "
          f"{len(result.newly_ingested)} ingested, "
          f"{result.skipped_existing} skipped, {result.failed} failed\n")

    all_ok = True
    for name, ok, detail in checks:
        symbol = "✓" if ok else "✗"
        print(f"  {symbol} {name}")
        print(f"      {detail}")
        if not ok:
            all_ok = False

    print()
    if all_ok:
        print("  ALL CHECKS PASSED — SEC → PostgreSQL → Redis flow verified")
        print("=" * 60 + "\n")
    else:
        print("  TEST FAILED — see details above")
        print("=" * 60 + "\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
