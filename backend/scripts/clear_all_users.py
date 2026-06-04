"""Clear all user-owned data from the database (irreversible). Run create_apple_reviewer after."""

from __future__ import annotations

import asyncio

from sqlalchemy import text

from backend.app.database import engine


async def clear_all_users() -> None:
    statements = [
        "DELETE FROM referrals",
        "DELETE FROM referral_codes",
        "DELETE FROM referral_credits",
        "DELETE FROM device_tokens",
        "DELETE FROM notes",
        "DELETE FROM watchlist",
        "DELETE FROM alerts",
        "DELETE FROM holdings",
        "DELETE FROM portfolios",
        "DELETE FROM subscriptions",
        "DELETE FROM credits",
        "DELETE FROM users",
    ]
    async with engine.begin() as conn:
        for stmt in statements:
            await conn.execute(text(stmt))
    print("All user data cleared successfully")
    print("Database is clean and ready for real subscribers")


def main() -> None:
    asyncio.run(clear_all_users())


if __name__ == "__main__":
    main()
