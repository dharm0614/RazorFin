"""Create or refresh the App Store reviewer account (run against production DB)."""

from __future__ import annotations

import asyncio
import os
import secrets
import string
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select

from backend.app.auth import hash_password
from backend.app.database import AsyncSessionLocal
from backend.app.models import Credit, Holding, Portfolio, Subscription, User
from backend.app.reviewer import APPLE_REVIEWER_EMAIL


def _reviewer_password() -> str:
    """Read REVIEWER_PASSWORD. Importing backend.app.auth loads .env through config.py."""
    password = os.environ.get("REVIEWER_PASSWORD", "").strip()
    if not password:
        raise SystemExit(
            "REVIEWER_PASSWORD is not set. Add it to .env or the environment before running this script."
        )
    return password


DEMO_HOLDINGS = [
    ("AAPL", "Apple Inc."),
    ("MSFT", "Microsoft Corporation"),
    ("TSLA", "Tesla, Inc."),
    ("GOOGL", "Alphabet Inc."),
    ("AMZN", "Amazon.com, Inc."),
]

_REFERRAL_ALPHABET = string.ascii_uppercase + string.digits


def _referral_code() -> str:
    return "".join(secrets.choice(_REFERRAL_ALPHABET) for _ in range(8))


async def create_reviewer() -> None:
    email = APPLE_REVIEWER_EMAIL
    reviewer_password = _reviewer_password()
    period_end = datetime(2099, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                id=uuid.uuid4(),
                email=email,
                first_name="Apple",
                last_name="Reviewer",
                password_hash=hash_password(reviewer_password),
                email_verified=True,
                email_verification_token=None,
                subscription_status="active",
                referral_code=_referral_code(),
                is_active=True,
            )
            session.add(user)
            await session.flush()
        else:
            user.password_hash = hash_password(reviewer_password)
            user.email_verified = True
            user.email_verification_token = None
            user.subscription_status = "active"
            user.is_active = True
            user.first_name = user.first_name or "Apple"
            user.last_name = user.last_name or "Reviewer"
            if not user.referral_code:
                user.referral_code = _referral_code()

        subs = (
            await session.scalars(
                select(Subscription).where(Subscription.user_id == user.id)
            )
        ).all()
        if subs:
            sub = max(subs, key=lambda s: s.id)
        else:
            sub = Subscription(id=uuid.uuid4(), user_id=user.id)
            session.add(sub)
        sub.plan_type = "platinum"
        sub.status = "active"
        sub.current_period_end = period_end
        sub.trial_end = None

        credit = await session.scalar(select(Credit).where(Credit.user_id == user.id))
        if credit is None:
            session.add(
                Credit(
                    user_id=user.id,
                    credits_remaining=9999,
                    credits_used=0,
                )
            )
        else:
            credit.credits_remaining = 9999

        portfolio = await session.scalar(
            select(Portfolio).where(Portfolio.user_id == user.id)
        )
        if portfolio is None:
            portfolio = Portfolio(id=uuid.uuid4(), user_id=user.id)
            session.add(portfolio)
            await session.flush()

        await session.execute(
            delete(Holding).where(Holding.portfolio_id == portfolio.id)
        )
        now = datetime.now(timezone.utc)
        for ticker, company_name in DEMO_HOLDINGS:
            session.add(
                Holding(
                    portfolio_id=portfolio.id,
                    ticker=ticker,
                    company_name=company_name,
                    quantity=10.0,
                    market_value=1000.0,
                    last_updated=now,
                )
            )

        await session.commit()

    from backend.app.init_db import ensure_schema_updates

    await ensure_schema_updates()

    print("Apple reviewer account created successfully")
    print(f"Email: {email}")
    print("Password: loaded from REVIEWER_PASSWORD")
    print("Plan: Platinum")
    print("Verified: Yes")
    print("Expires: Never")
    print(f"Portfolio holdings: {', '.join(t[0] for t in DEMO_HOLDINGS)}")


if __name__ == "__main__":
    asyncio.run(create_reviewer())
