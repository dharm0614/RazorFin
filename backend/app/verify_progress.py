"""
Production health check for RazorFin infrastructure and EDGAR pipeline.

Runs against live PostgreSQL (Railway), Redis (Upstash), and Pinecone.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select, text

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import (
    Alert,
    Base,
    Chunk,
    Company,
    Credit,
    DeviceToken,
    Filing,
    HealthScore,
    Holding,
    Portfolio,
    Referral,
    Subscription,
    User,
)
from backend.app.pinecone_client import PINECONE_INDEX_NAME, get_index
from backend.app.redis_client import (
    ALERT_DELIVERY_QUEUE,
    EMBEDDING_GENERATION_QUEUE,
    FILING_PROCESSING_QUEUE,
    close_redis,
    get_redis,
)

EXPECTED_TABLES: tuple[str, ...] = tuple(sorted(Base.metadata.tables.keys()))


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


@dataclass
class Report:
    results: list[CheckResult] = field(default_factory=list)

    def add(self, name: str, passed: bool, detail: str) -> None:
        self.results.append(CheckResult(name=name, passed=passed, detail=detail))

    def print_summary(self) -> None:
        passed = [r for r in self.results if r.passed]
        failed = [r for r in self.results if not r.passed]

        print("\n" + "=" * 60)
        print("RAZORFIN PRODUCTION VERIFICATION SUMMARY")
        print("=" * 60)

        if passed:
            print("\nPassed:")
            for r in passed:
                print(f"  ✓ {r.name}")
                for line in r.detail.splitlines():
                    print(f"      {line}")

        if failed:
            print("\nNeeds attention:")
            for r in failed:
                print(f"  ✗ {r.name}")
                for line in r.detail.splitlines():
                    print(f"      {line}")

        print(
            f"\n  Total: {len(passed)} passed, {len(failed)} need attention "
            f"(of {len(self.results)} checks)"
        )
        print("=" * 60 + "\n")


async def check_postgresql_rows(report: Report) -> None:
    """Check 1 — row counts and key pipeline metrics."""
    print("\n--- Check 1: PostgreSQL table row counts ---\n")

    try:
        async with AsyncSessionLocal() as session:
            table_counts: dict[str, int] = {}
            for table_name in EXPECTED_TABLES:
                result = await session.execute(
                    text(f'SELECT COUNT(*) FROM "{table_name}"')
                )
                table_counts[table_name] = int(result.scalar_one())

            for name in EXPECTED_TABLES:
                print(f"  {name:20s} {table_counts[name]:,}")

            companies = table_counts["companies"]
            filings = table_counts["filings"]
            chunks = table_counts["chunks"]
            alerts = table_counts["alerts"]
            users = table_counts["users"]

            print(f"\n  Highlights:")
            print(f"    companies: {companies:,}")
            print(f"    filings:   {filings:,}")
            print(f"    chunks:    {chunks:,}")
            print(f"    alerts:    {alerts:,}")
            print(f"    users:     {users:,}")

            status_result = await session.execute(
                select(Filing.processing_status, func.count())
                .group_by(Filing.processing_status)
                .order_by(Filing.processing_status)
            )
            status_rows = status_result.all()

            print(f"\n  Filing processing_status breakdown:")
            if status_rows:
                for status, count in status_rows:
                    label = status if status is not None else "(null)"
                    print(f"    {label:20s} {count:,}")
            else:
                print("    (no filings yet)")

            companies_ok = companies > 0
            report.add(
                "PostgreSQL row counts",
                True,
                f"Queried {len(EXPECTED_TABLES)} tables. "
                f"companies={companies:,}, filings={filings:,}, chunks={chunks:,}, "
                f"alerts={alerts:,}, users={users:,}.",
            )
            if not companies_ok:
                report.add(
                    "Companies table seeded",
                    False,
                    "companies table is empty — run seed_companies.py",
                )
            else:
                report.add(
                    "Companies table seeded",
                    True,
                    f"{companies:,} companies in database",
                )

    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        report.add("PostgreSQL row counts", False, str(exc))


async def check_postgresql_schema(report: Report) -> None:
    """Check 2 — confirm all 12 ORM tables exist in public schema."""
    print("\n--- Check 2: PostgreSQL schema (12 tables) ---\n")

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_type = 'BASE TABLE'
                    ORDER BY table_name
                    """
                )
            )
            db_tables = {row[0] for row in result.fetchall()}

        missing = [t for t in EXPECTED_TABLES if t not in db_tables]
        extra = sorted(db_tables - set(EXPECTED_TABLES))

        for name in EXPECTED_TABLES:
            symbol = "✓" if name in db_tables else "✗"
            print(f"  {symbol} {name}")

        if extra:
            print(f"\n  Additional tables in database: {', '.join(extra)}")

        if missing:
            detail = f"Missing tables: {', '.join(missing)}"
            print(f"\n  ✗ {detail}")
            report.add("PostgreSQL schema (12 tables)", False, detail)
        else:
            detail = f"All {len(EXPECTED_TABLES)} tables present"
            print(f"\n  ✓ {detail}")
            report.add("PostgreSQL schema (12 tables)", True, detail)

    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        report.add("PostgreSQL schema (12 tables)", False, str(exc))


async def check_redis_queues(report: Report) -> None:
    """Check 3 — job counts in each arq queue."""
    print("\n--- Check 3: Redis queue depths ---\n")

    queues = {
        "FILING_PROCESSING_QUEUE": FILING_PROCESSING_QUEUE,
        "ALERT_DELIVERY_QUEUE": ALERT_DELIVERY_QUEUE,
        "EMBEDDING_GENERATION_QUEUE": EMBEDDING_GENERATION_QUEUE,
    }

    try:
        redis = get_redis()
        await redis.ping()
        lines: list[str] = []
        for label, queue_name in queues.items():
            depth = int(await redis.zcard(queue_name))
            print(f"  {label}")
            print(f"    key:   {queue_name}")
            print(f"    jobs:  {depth:,}\n")
            lines.append(f"{label}={depth:,}")

        report.add(
            "Redis queue depths",
            True,
            "; ".join(lines),
        )
    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        report.add("Redis queue depths", False, str(exc))


def check_pinecone_stats(report: Report) -> None:
    """Check 4 — Pinecone index statistics (sync client)."""
    print("\n--- Check 4: Pinecone index stats ---\n")

    try:
        index = get_index()
        stats = index.describe_index_stats()

        total_vectors = stats.total_vector_count
        dimension = stats.dimension
        fullness = stats.index_fullness
        fullness_pct = fullness * 100.0

        print(f"  Index:              {PINECONE_INDEX_NAME}")
        print(f"  Total vector count: {total_vectors:,}")
        print(f"  Dimension:          {dimension}")
        print(f"  Index fullness:     {fullness_pct:.2f}%")

        report.add(
            "Pinecone index stats",
            True,
            f"vectors={total_vectors:,}, dimension={dimension}, "
            f"fullness={fullness_pct:.2f}%",
        )
    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        report.add("Pinecone index stats", False, str(exc))


async def check_most_recent_filing(report: Report) -> None:
    """Check 5 — latest filing in PostgreSQL."""
    print("\n--- Check 5: Most recent filing ---\n")

    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Filing)
                .order_by(Filing.filed_at.desc().nulls_last())
                .limit(1)
            )
            filing = result.scalar_one_or_none()

        if filing is None:
            print("  No filings in database yet.")
            report.add(
                "Most recent filing",
                False,
                "filings table is empty — run the EDGAR poller",
            )
            return

        raw_len = len(filing.raw_text) if filing.raw_text else 0
        filed_display = (
            filing.filed_at.isoformat() if filing.filed_at else "(not set)"
        )

        print(f"  Ticker:             {filing.ticker}")
        print(f"  Filing type:        {filing.filing_type}")
        print(f"  Filed date:         {filed_display}")
        print(f"  Processing status:  {filing.processing_status}")
        print(f"  Accession:          {filing.accession_number}")
        print(f"  Raw text size:      {raw_len:,} characters")

        ok = filing.processing_status is not None and raw_len > 0
        report.add(
            "Most recent filing",
            ok,
            f"{filing.ticker} {filing.filing_type} | status={filing.processing_status} "
            f"| raw_text={raw_len:,} chars | filed_at={filed_display}",
        )
        if not ok:
            report.add(
                "Most recent filing data quality",
                False,
                "missing processing_status or empty raw_text",
            )

    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        report.add("Most recent filing", False, str(exc))


async def check_edgar_pipeline_health(report: Report) -> None:
    """Check 6 — recency of last ingested filing."""
    print("\n--- Check 6: EDGAR pipeline health ---\n")

    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(func.max(Filing.filed_at))
            )
            last_filed_at: Optional[datetime] = result.scalar_one_or_none()

        if last_filed_at is None:
            print("  No filings with filed_at timestamp.")
            report.add(
                "EDGAR pipeline health",
                False,
                "no filings ingested yet",
            )
            return

        if last_filed_at.tzinfo is None:
            last_filed_at = last_filed_at.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        delta = now - last_filed_at.astimezone(timezone.utc)
        minutes_ago = int(delta.total_seconds() // 60)

        print(f"  Last filed_at:  {last_filed_at.isoformat()}")
        print(f"  Minutes ago:  {minutes_ago:,}")

        # filed_at is SEC filing date, not ingestion time — warn if very old
        stale = minutes_ago > 60 * 24 * 7  # > 7 days
        poller_note = (
            "Note: filed_at is the SEC filing date, not poller ingest time. "
            "Recent SEC filings may show an older filed_at if feeds list past filings."
        )
        print(f"\n  {poller_note}")

        if stale:
            report.add(
                "EDGAR pipeline health",
                False,
                f"most recent filed_at is {minutes_ago:,} minutes ago (>7 days)",
            )
        else:
            report.add(
                "EDGAR pipeline health",
                True,
                f"most recent filed_at is {minutes_ago:,} minutes ago",
            )

    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        report.add("EDGAR pipeline health", False, str(exc))


async def run_verification() -> int:
    report = Report()

    print("=" * 60)
    print("RazorFin production verification")
    print("=" * 60)

    await check_postgresql_rows(report)
    await check_postgresql_schema(report)
    await check_redis_queues(report)
    await asyncio.to_thread(check_pinecone_stats, report)

    await check_most_recent_filing(report)
    await check_edgar_pipeline_health(report)

    await close_redis()
    await engine.dispose()

    report.print_summary()
    failed = sum(1 for r in report.results if not r.passed)
    return 1 if failed else 0


def main() -> None:
    """Entry point: python -m backend.app.verify_progress"""
    exit_code = asyncio.run(run_verification())
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
