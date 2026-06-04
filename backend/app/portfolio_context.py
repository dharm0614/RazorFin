"""Portfolio holdings context for AI chat."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models import Company, Holding, Portfolio


async def get_user_portfolio_tickers(db: AsyncSession, user_id) -> list[str]:
    portfolio = await db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user_id)
        .options(selectinload(Portfolio.holdings))
    )
    if not portfolio or not portfolio.holdings:
        return []
    tickers: list[str] = []
    seen: set[str] = set()
    for h in portfolio.holdings:
        t = (h.ticker or "").upper()
        if t and t not in seen:
            seen.add(t)
            tickers.append(t)
    return tickers


async def build_portfolio_context(db: AsyncSession, user_id) -> tuple[str, list[str]]:
    """
    Returns (prompt block, ticker list) for the subscriber's monitored portfolio.
    """
    portfolio = await db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user_id)
        .options(selectinload(Portfolio.holdings))
    )
    if not portfolio or not portfolio.holdings:
        return (
            "SUBSCRIBER PORTFOLIO: The subscriber has no companies in their portfolio yet.\n",
            [],
        )

    lines: list[str] = []
    tickers: list[str] = []
    for h in portfolio.holdings:
        t = (h.ticker or "").upper()
        if not t:
            continue
        tickers.append(t)
        company = await db.scalar(select(Company).where(Company.ticker == t))
        name = company.company_name if company else h.company_name or t
        parts = [f"- {t}: {name}"]
        if company and company.data_status:
            parts.append(f"data_status={company.data_status}")
        lines.append(" | ".join(parts))

    block = (
        "SUBSCRIBER PORTFOLIO (companies they own and monitor — use for portfolio-level questions):\n"
        + "\n".join(lines)
        + "\n\nWhen the subscriber asks about their portfolio, holdings, or which companies need attention, "
        "answer across ALL of these tickers. Cite filings using [[CITE:filing_uuid:section_slug]] from excerpts.\n"
    )
    return block, tickers
