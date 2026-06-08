"""User profile and referral API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.subscription_routes import apply_referral_for_user
from backend.app.auth import get_current_user
from backend.app.credits_service import get_or_create_credits
from backend.app.database import get_db
from backend.app.models import Referral, Subscription, User
from backend.app.notification_preferences import (
    NOTIFICATION_TYPES,
    normalize_preferences,
)

router = APIRouter(tags=["user"])


class UserProfileResponse(BaseModel):
    email: str
    subscription_status: str
    plan_type: Optional[str]
    credits_remaining: int
    rollover_credits: int
    referral_code: Optional[str]
    active_referral_count: int
    discount_percentage: float
    created_at: datetime


class UserReferralRequest(BaseModel):
    referral_code: str = Field(min_length=1, max_length=64)


class NotificationPreferencesResponse(BaseModel):
    preferences: dict[str, bool]


class NotificationPreferencesUpdateRequest(BaseModel):
    preferences: dict[str, bool] = Field(default_factory=dict)


@router.get("/profile", response_model=UserProfileResponse)
async def user_profile(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    result = await db.execute(
        select(User)
        .where(User.id == user.id)
        .options(selectinload(User.credits), selectinload(User.subscriptions))
    )
    user = result.scalar_one()

    credit = user.credits
    if credit is None:
        credit = await get_or_create_credits(db, user.id)
        await db.commit()

    sub = max(user.subscriptions, key=lambda s: s.id) if user.subscriptions else None
    active_count = await db.scalar(
        select(func.count())
        .select_from(Referral)
        .where(Referral.referrer_id == user.id, Referral.status == "active")
    )

    return UserProfileResponse(
        email=user.email,
        subscription_status=user.subscription_status,
        plan_type=sub.plan_type if sub else None,
        credits_remaining=credit.credits_remaining if credit else 0,
        rollover_credits=credit.rollover_credits if credit else 0,
        referral_code=user.referral_code,
        active_referral_count=int(active_count or 0),
        discount_percentage=sub.discount_percentage if sub else 0.0,
        created_at=user.created_at,
    )


@router.get("/notification-preferences", response_model=NotificationPreferencesResponse)
async def get_notification_preferences(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferencesResponse:
    row = await db.scalar(select(User).where(User.id == user.id))
    return NotificationPreferencesResponse(
        preferences=normalize_preferences(row.notification_preferences if row else None)
    )


@router.patch("/notification-preferences", response_model=NotificationPreferencesResponse)
async def update_notification_preferences(
    body: NotificationPreferencesUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferencesResponse:
    row = await db.scalar(select(User).where(User.id == user.id))
    current = normalize_preferences(row.notification_preferences if row else None)
    for key in NOTIFICATION_TYPES:
        if key in body.preferences:
            current[key] = bool(body.preferences[key])
    row.notification_preferences = current
    await db.commit()
    await db.refresh(row)
    return NotificationPreferencesResponse(preferences=current)


@router.post("/referral")
async def apply_user_referral(
    body: UserReferralRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await apply_referral_for_user(db, user, body.referral_code)
    return {
        "applied_discount_percentage": result.get("discount_percentage", 0),
        **result,
    }
