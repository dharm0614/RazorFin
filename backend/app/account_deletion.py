"""Permanently delete a user account and all owned data."""

from __future__ import annotations

import logging
from uuid import UUID

import stripe
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Subscription, User
from config import settings

logger = logging.getLogger(__name__)

stripe.api_key = settings.stripe_secret_key


async def _cancel_stripe_for_user(session: AsyncSession, user: User) -> None:
    sub_row = await session.scalar(
        select(Subscription).where(Subscription.user_id == user.id)
    )
    if sub_row and sub_row.stripe_subscription_id:
        try:
            stripe.Subscription.delete(sub_row.stripe_subscription_id)
        except stripe.StripeError as exc:
            logger.warning(
                "Stripe subscription delete failed for user %s: %s",
                user.id,
                exc.user_message or str(exc),
            )

    if user.stripe_customer_id:
        try:
            stripe.Customer.delete(user.stripe_customer_id)
        except stripe.StripeError as exc:
            logger.warning(
                "Stripe customer delete failed for user %s: %s",
                user.id,
                exc.user_message or str(exc),
            )


async def delete_user_account(session: AsyncSession, user: User) -> None:
    """Delete all rows owned by user, cancel Stripe, then remove the user."""
    user_id: UUID = user.id
    await _cancel_stripe_for_user(session, user)

    await session.execute(
        update(User).where(User.referred_by == user_id).values(referred_by=None)
    )

    deletes = [
        "DELETE FROM chat_messages WHERE session_id IN (SELECT id FROM chat_sessions WHERE user_id = :uid)",
        "DELETE FROM chat_sessions WHERE user_id = :uid",
        "DELETE FROM investment_theses WHERE user_id = :uid",
        "DELETE FROM decision_support_cache WHERE user_id = :uid",
        "DELETE FROM referrals WHERE referrer_id = :uid OR referred_id = :uid",
        "DELETE FROM referral_credits WHERE user_id = :uid",
        "DELETE FROM device_tokens WHERE user_id = :uid",
        "DELETE FROM notes WHERE user_id = :uid",
        "DELETE FROM alerts WHERE user_id = :uid",
        "DELETE FROM watchlist WHERE user_id = :uid",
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
