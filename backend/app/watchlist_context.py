"""Watchlist holdings context for AI chat."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Company, Watchlist


async def build_watchlist_context(db: AsyncSession, user_id) -> tuple[str, list[str]]:
    """
    Returns (prompt block, ticker list) for the subscriber's research watchlist.
    """
    result = await db.execute(
        select(Watchlist)
        .where(Watchlist.user_id == user_id)
        .order_by(Watchlist.added_at.desc())
    )
    rows = list(result.scalars().all())
    if not rows:
        return (
            "SUBSCRIBER'S RESEARCH WATCHLIST: The subscriber has no companies on their "
            "watchlist yet.\n",
            [],
        )

    lines: list[str] = []
    tickers: list[str] = []
    for row in rows:
        t = (row.ticker or "").upper()
        if not t:
            continue
        tickers.append(t)
        company = await db.scalar(select(Company).where(Company.ticker == t))
        name = company.company_name if company else t
        parts = [f"- {t}: {name}"]
        if company and company.data_status:
            parts.append(f"data_status={company.data_status}")
        lines.append(" | ".join(parts))

    block = (
        "SUBSCRIBER'S RESEARCH WATCHLIST (companies they are considering investing in — "
        "they do NOT currently own these stocks):\n"
        + "\n".join(lines)
        + "\n\nThe subscriber is researching these companies as potential investments. "
        "Help them evaluate whether to invest based on SEC filings, financial metrics, "
        "earnings history, and insider activity.\n"
    )
    return block, tickers
