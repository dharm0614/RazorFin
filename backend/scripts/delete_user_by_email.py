"""Delete a single user and all owned rows by email (for testing signup again)."""

from __future__ import annotations

import argparse
import asyncio
import sys
from uuid import UUID

from sqlalchemy import select, text, update

from backend.app.database import AsyncSessionLocal
from backend.app.models import User


async def delete_user_by_email(email: str) -> None:
    normalized = email.strip().lower()
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == normalized))
        if user is None:
            print(f"No user found for {normalized}")
            return

        user_id: UUID = user.id
        print(f"Deleting user {normalized} ({user_id})…")

        await session.execute(
            update(User).where(User.referred_by == user_id).values(referred_by=None)
        )

        deletes = [
            "DELETE FROM referrals WHERE referrer_id = :uid OR referred_id = :uid",
            "DELETE FROM referral_credits WHERE user_id = :uid",
            "DELETE FROM device_tokens WHERE user_id = :uid",
            "DELETE FROM notes WHERE user_id = :uid",
            "DELETE FROM watchlist WHERE user_id = :uid",
            "DELETE FROM alerts WHERE user_id = :uid",
            "DELETE FROM holdings WHERE portfolio_id IN (SELECT id FROM portfolios WHERE user_id = :uid)",
            "DELETE FROM portfolios WHERE user_id = :uid",
            "DELETE FROM subscriptions WHERE user_id = :uid",
            "DELETE FROM credits WHERE user_id = :uid",
            "DELETE FROM users WHERE id = :uid",
        ]
        params = {"uid": user_id}
        for stmt in deletes:
            try:
                await session.execute(text(stmt), params)
            except Exception as exc:
                if "UndefinedTableError" in type(exc).__name__ or "does not exist" in str(exc):
                    continue
                raise

        await session.commit()
        print(f"Deleted {normalized} and all related data.")


def main() -> None:
    from config import get_settings

    raw = get_settings().reviewer_emails or ""
    configured = [part.strip() for part in raw.split(",") if part.strip()]
    default = configured[0] if len(configured) == 1 else None
    parser = argparse.ArgumentParser(description="Delete one user by email")
    parser.add_argument(
        "email",
        nargs="?",
        default=default,
        help="User email to delete (default: the single address in REVIEWER_EMAILS)",
    )
    args = parser.parse_args()
    if not args.email:
        parser.error("Pass an email, or set REVIEWER_EMAILS to exactly one address.")
    asyncio.run(delete_user_by_email(args.email))


if __name__ == "__main__":
    main()
