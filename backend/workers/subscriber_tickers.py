"""Tickers held in any active subscriber portfolio or watchlist."""

from __future__ import annotations

from sqlalchemy import text

from backend.app.database import engine

ACTIVE_SUBSCRIBER_TICKERS_SQL = """
    SELECT DISTINCT ticker FROM (
        SELECT UPPER(h.ticker) AS ticker
        FROM holdings h
        JOIN portfolios p ON p.id = h.portfolio_id
        JOIN users u ON u.id = p.user_id
        WHERE u.is_active = true

        UNION

        SELECT UPPER(w.ticker) AS ticker
        FROM watchlist w
        JOIN users u ON u.id = w.user_id
        WHERE u.is_active = true
    ) active_tickers
    ORDER BY ticker
"""


async def get_active_subscriber_tickers() -> list[str]:
    async with engine.connect() as conn:
        result = await conn.execute(text(ACTIVE_SUBSCRIBER_TICKERS_SQL))
        return [row[0] for row in result.fetchall() if row[0]]
