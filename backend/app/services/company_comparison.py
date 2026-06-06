"""Side-by-side company comparison data for 2–3 tickers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.filing_activity import latest_filing_activity
from backend.app.models import Company


async def _latest_financials(db: AsyncSession, ticker: str) -> dict[str, Any]:
    row = await db.execute(
        text(
            """
            SELECT revenue, net_income, gross_margin, operating_margin, revenue_growth_yoy
            FROM financial_metrics
            WHERE ticker = :ticker AND period_type = 'quarterly'
            ORDER BY period_end DESC
            LIMIT 1
            """
        ),
        {"ticker": ticker},
    )
    r = row.fetchone()
    if not r:
        return {}
    return {
        "revenue": r.revenue,
        "net_income": r.net_income,
        "gross_margin": float(r.gross_margin) if r.gross_margin is not None else None,
        "operating_margin": float(r.operating_margin) if r.operating_margin is not None else None,
        "revenue_growth_yoy": float(r.revenue_growth_yoy) if r.revenue_growth_yoy is not None else None,
    }


async def _latest_valuation(db: AsyncSession, ticker: str) -> dict[str, Any]:
    row = await db.execute(
        text(
            """
            SELECT pe_ratio, roe, roic, debt_to_equity
            FROM key_metrics
            WHERE ticker = :ticker AND period_type = 'quarterly'
            ORDER BY period_end DESC
            LIMIT 1
            """
        ),
        {"ticker": ticker},
    )
    r = row.fetchone()
    if not r:
        profile_row = await db.execute(
            text(
                "SELECT pe_ratio FROM company_profiles WHERE ticker = :ticker LIMIT 1"
            ),
            {"ticker": ticker},
        )
        pr = profile_row.fetchone()
        return {
            "pe_ratio": float(pr.pe_ratio) if pr and pr.pe_ratio is not None else None,
            "roe": None,
            "roic": None,
            "debt_to_equity": None,
        }
    return {
        "pe_ratio": float(r.pe_ratio) if r.pe_ratio is not None else None,
        "roe": float(r.roe) if r.roe is not None else None,
        "roic": float(r.roic) if r.roic is not None else None,
        "debt_to_equity": float(r.debt_to_equity) if r.debt_to_equity is not None else None,
    }


async def _latest_price(db: AsyncSession, ticker: str) -> tuple[Optional[float], Optional[float]]:
    row = await db.execute(
        text(
            """
            SELECT close, change_percent
            FROM stock_prices
            WHERE ticker = :ticker
            ORDER BY date DESC
            LIMIT 1
            """
        ),
        {"ticker": ticker},
    )
    r = row.fetchone()
    if not r:
        return None, None
    return (
        float(r.close) if r.close is not None else None,
        float(r.change_percent) if r.change_percent is not None else None,
    )


async def _insider_90d(db: AsyncSession, ticker: str) -> dict[str, Any]:
    row = await db.execute(
        text(
            """
            SELECT
                COUNT(*) FILTER (WHERE transaction_type = 'P') AS buys,
                COUNT(*) FILTER (WHERE transaction_type = 'S') AS sells,
                COALESCE(SUM(total_value) FILTER (WHERE transaction_type = 'P'), 0) AS buy_value,
                COALESCE(SUM(total_value) FILTER (WHERE transaction_type = 'S'), 0) AS sell_value
            FROM insider_transactions
            WHERE ticker = :ticker
              AND transaction_date > NOW() - INTERVAL '90 days'
            """
        ),
        {"ticker": ticker},
    )
    r = row.fetchone()
    buys = int(r.buys or 0) if r else 0
    sells = int(r.sells or 0) if r else 0
    buy_value = float(r.buy_value or 0) if r else 0.0
    sell_value = float(r.sell_value or 0) if r else 0.0
    if buy_value > sell_value:
        sentiment = "bullish"
    elif sell_value > buy_value:
        sentiment = "bearish"
    else:
        sentiment = "neutral"
    return {
        "buys_90d": buys,
        "sells_90d": sells,
        "buy_value": buy_value,
        "sell_value": sell_value,
        "sentiment": sentiment,
    }


async def _earnings_surprises(db: AsyncSession, ticker: str) -> dict[str, Any]:
    row = await db.execute(
        text(
            """
            SELECT AVG(surprise_percent) AS avg_surprise, COUNT(*) AS quarters_tracked
            FROM (
                SELECT surprise_percent
                FROM earnings_surprises
                WHERE ticker = :ticker
                ORDER BY period_end DESC
                LIMIT 8
            ) recent
            """
        ),
        {"ticker": ticker},
    )
    r = row.fetchone()
    avg = float(r.avg_surprise) if r and r.avg_surprise is not None else None
    return {
        "avg_surprise_percent": round(avg, 2) if avg is not None else None,
        "quarters_tracked": int(r.quarters_tracked or 0) if r else 0,
    }


async def build_ticker_comparison(
    db: AsyncSession,
    ticker: str,
    user_id: UUID,
) -> Optional[dict[str, Any]]:
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    if company is None:
        return None

    profile_row = await db.execute(
        text(
            """
            SELECT company_name, sector, market_cap, description, pe_ratio
            FROM company_profiles
            WHERE ticker = :ticker
            LIMIT 1
            """
        ),
        {"ticker": ticker},
    )
    profile = profile_row.fetchone()

    name = (
        (profile.company_name if profile else None)
        or company.company_name
        or ticker
    )
    sector = profile.sector if profile else None
    market_cap = profile.market_cap if profile else None

    current_price, price_change = await _latest_price(db, ticker)
    financials = await _latest_financials(db, ticker)
    valuation = await _latest_valuation(db, ticker)
    insider = await _insider_90d(db, ticker)
    earnings = await _earnings_surprises(db, ticker)

    activity = await latest_filing_activity(db, ticker, user_id)

    return {
        "name": name,
        "sector": sector,
        "market_cap": market_cap,
        "current_price": current_price,
        "price_change": price_change,
        "financials": financials,
        "valuation": valuation,
        "insider_activity": insider,
        "filing": {
            "last_filing_type": activity.last_filing_type,
            "last_filing_date": (
                activity.last_filing_date.isoformat() if activity.last_filing_date else None
            ),
            "has_material_changes": activity.material_changes_detected,
        },
        "earnings": earnings,
    }


async def compare_companies_data(
    db: AsyncSession,
    tickers: list[str],
    user_id: UUID,
) -> dict[str, Any]:
    ticker_list = [t.strip().upper() for t in tickers if t.strip()][:3]
    results: dict[str, Any] = {}
    for ticker in ticker_list:
        data = await build_ticker_comparison(db, ticker, user_id)
        if data:
            results[ticker] = data
    return {
        "tickers": ticker_list,
        "comparison": results,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
