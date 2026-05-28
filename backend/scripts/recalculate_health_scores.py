"""
Recalculate structural health scores for companies with seeded filings.

Usage:
  python -m backend.scripts.recalculate_health_scores --limit 3
  python -m backend.scripts.recalculate_health_scores --tickers AAPL MSFT GOOGL
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from sqlalchemy import func, select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.health_scores import MIN_FILINGS_FOR_SCORE, refresh_portfolio_health_score
from backend.app.models import Company, Filing, HealthScore


async def _tickers_with_filings(limit: int) -> list[str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Filing.ticker, func.count().label("n"))
            .where(Filing.processing_status == "complete")
            .group_by(Filing.ticker)
            .having(func.count() >= MIN_FILINGS_FOR_SCORE)
            .order_by(func.count().desc())
            .limit(limit)
        )
        return [row[0].upper() for row in result.all()]


def _print_row(ticker: str, health: HealthScore) -> None:
    print(f"\n{'=' * 60}")
    print(f"Ticker: {ticker}")
    print(f"Composite score: {health.composite_score}")
    print(f"Score label: {health.score_label}")
    print(f"Score color: {health.score_color}")
    print(f"Insufficient data: {health.insufficient_data}")
    print("Component scores:")
    print(f"  Risk factors (30%): {health.component_risk_factors:.2f}")
    print(f"  Audit (25%):         {health.component_audit:.2f}")
    print(f"  Guidance (20%):      {health.component_guidance:.2f}")
    print(f"  Insider (15%):       {health.component_insider:.2f}")
    print(f"  Cash (10%):          {health.component_cash:.2f}")
    print("Positive signals:")
    for s in health.positive_signals or []:
        print(f"  + {s}")
    if not health.positive_signals:
        print("  (none)")
    print("Negative signals:")
    for s in health.negative_signals or []:
        print(f"  - {s}")
    if not health.negative_signals:
        print("  (none)")
    print(f"Health score row id: {health.id}")
    print(f"Filing id: {health.filing_id}")


async def _verify_db_columns(ticker: str) -> None:
    async with AsyncSessionLocal() as session:
        row = await session.scalar(
            select(HealthScore)
            .where(HealthScore.ticker == ticker.upper())
            .order_by(HealthScore.calculated_at.desc())
            .limit(1)
        )
        if row is None:
            print(f"  DB verify {ticker}: NO ROW")
            return
        cols = {
            "composite_score": row.composite_score,
            "score_label": row.score_label,
            "score_color": row.score_color,
            "component_risk_factors": row.component_risk_factors,
            "component_audit": row.component_audit,
            "component_guidance": row.component_guidance,
            "component_insider": row.component_insider,
            "component_cash": row.component_cash,
            "positive_signals": row.positive_signals,
            "negative_signals": row.negative_signals,
            "insufficient_data": row.insufficient_data,
        }
        missing = [k for k, v in cols.items() if v is None and k not in ("positive_signals", "negative_signals")]
        ok = not missing
        print(f"  DB verify {ticker}: {'OK' if ok else 'MISSING ' + str(missing)}")
        print(f"    stored columns: {json.dumps(cols, default=str)}")


async def run(tickers: list[str]) -> int:
    if not tickers:
        print("No tickers with enough complete filings found.", file=sys.stderr)
        return 1

    print(f"Recalculating structural health for: {', '.join(tickers)}")
    failed = 0
    for ticker in tickers:
        try:
            health = await refresh_portfolio_health_score(ticker)
            if health is None:
                print(f"\n{ticker}: skipped (no complete filings)")
                failed += 1
                continue
            _print_row(ticker, health)
            await _verify_db_columns(ticker)
        except Exception as exc:
            print(f"\n{ticker}: ERROR {exc}", file=sys.stderr)
            failed += 1

    await engine.dispose()
    return 0 if failed == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Recalculate structural health scores")
    parser.add_argument("--limit", type=int, default=3, help="Max tickers (default 3)")
    parser.add_argument("--tickers", nargs="*", help="Explicit tickers")
    args = parser.parse_args()

    async def _main() -> int:
        if args.tickers:
            tickers = [t.upper() for t in args.tickers[: args.limit or len(args.tickers)]]
        else:
            tickers = await _tickers_with_filings(args.limit)
        return await run(tickers)

    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
