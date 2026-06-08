"""User notification preference keys and helpers."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select

from backend.app.database import AsyncSessionLocal
from backend.app.models import User

NOTIFICATION_TYPES = (
    "filing_alert",
    "pre_earnings_brief",
    "earnings_aftermath",
    "insider_activity",
    "earnings_date_reminder",
    "weekly_portfolio_digest",
    "price_target_change",
    "analyst_rating_change",
    "institutional_ownership_change",
)

DEFAULT_NOTIFICATION_PREFERENCES: dict[str, bool] = {
    key: True for key in NOTIFICATION_TYPES
}

PUSH_TYPE_TO_PREFERENCE: dict[str, str] = {
    "filing_alert": "filing_alert",
    "earnings_brief": "pre_earnings_brief",
    "earnings_aftermath": "earnings_aftermath",
    "insider_alert": "insider_activity",
    "earnings_date_reminder": "earnings_date_reminder",
    "weekly_portfolio_digest": "weekly_portfolio_digest",
    "price_target_change": "price_target_change",
    "analyst_rating_change": "analyst_rating_change",
    "institutional_ownership_change": "institutional_ownership_change",
}


def normalize_preferences(raw: dict[str, Any] | None) -> dict[str, bool]:
    merged = dict(DEFAULT_NOTIFICATION_PREFERENCES)
    if not raw:
        return merged
    for key in NOTIFICATION_TYPES:
        if key in raw:
            merged[key] = bool(raw[key])
    return merged


def preference_key_for_push(push_type: str | None) -> str | None:
    if not push_type:
        return None
    return PUSH_TYPE_TO_PREFERENCE.get(push_type)


async def user_accepts_notification(user_id: UUID, preference_key: str) -> bool:
    async with AsyncSessionLocal() as session:
        prefs = await session.scalar(
            select(User.notification_preferences).where(User.id == user_id)
        )
    normalized = normalize_preferences(prefs)
    return normalized.get(preference_key, True)
