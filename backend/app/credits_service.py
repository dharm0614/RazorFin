"""Credit balance operations shared by API routes and Stripe webhooks."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Credit, Subscription, User
from backend.app.reviewer import is_apple_reviewer_email

GOLD_BASE_CREDITS = 100
GOLD_MAX_CREDITS = 200


async def get_or_create_credits(session: AsyncSession, user_id: UUID) -> Credit:
    credit = await session.scalar(select(Credit).where(Credit.user_id == user_id))
    if credit is None:
        credit = Credit(user_id=user_id, credits_remaining=100, credits_used=0)
        session.add(credit)
        await session.flush()
    return credit


async def get_user_plan_type(session: AsyncSession, user_id: UUID) -> str | None:
    user = await session.get(User, user_id)
    if user and is_apple_reviewer_email(user.email):
        return "platinum"
    sub = await session.scalar(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.id.desc())
        .limit(1)
    )
    return sub.plan_type if sub else None


async def deduct_credit(session: AsyncSession, user_id: UUID) -> Credit:
    """Deduct one credit; raise 429 if exhausted."""
    credit = await get_or_create_credits(session, user_id)
    plan = await get_user_plan_type(session, user_id)

    if plan == "platinum":
        return credit

    if credit.credits_remaining <= 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Credits exhausted",
        )

    credit.credits_remaining -= 1
    credit.credits_used += 1
    await session.flush()
    return credit


async def reset_gold_credits(session: AsyncSession, user_id: UUID) -> Credit | None:
    """
    Reset Gold subscriber credits to 100 plus rollover (max 200 total).
    No-op for Platinum or free users.
    """
    plan = await get_user_plan_type(session, user_id)
    if plan != "gold":
        return None

    credit = await get_or_create_credits(session, user_id)
    rollover = min(credit.credits_remaining, GOLD_MAX_CREDITS - GOLD_BASE_CREDITS)
    credit.rollover_credits = rollover
    credit.credits_remaining = min(GOLD_BASE_CREDITS + rollover, GOLD_MAX_CREDITS)
    credit.credits_used = 0
    credit.billing_period = datetime.now(timezone.utc)
    await session.flush()
    return credit


async def sync_user_subscription_status(session: AsyncSession, user: User, status: str) -> None:
    user.subscription_status = status
