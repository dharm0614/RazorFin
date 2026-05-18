"""Authentication API routes."""

from __future__ import annotations

import secrets
import string
from datetime import datetime
from typing import Optional
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.app.credits_service import get_or_create_credits
from backend.app.database import get_db
from backend.app.models import Credit, Subscription, User
from config import settings

stripe.api_key = settings.stripe_secret_key

router = APIRouter(tags=["auth"])

_REFERRAL_ALPHABET = string.ascii_uppercase + string.digits


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    access_token: str
    user_id: UUID
    token_type: str = "bearer"


class MeResponse(BaseModel):
    email: str
    subscription_status: str
    plan_type: Optional[str]
    credits_remaining: int
    referral_code: Optional[str]
    created_at: datetime


def _generate_referral_code() -> str:
    return "".join(secrets.choice(_REFERRAL_ALPHABET) for _ in range(8))


async def _unique_referral_code(session: AsyncSession) -> str:
    for _ in range(20):
        code = _generate_referral_code()
        existing = await session.scalar(
            select(User.id).where(User.referral_code == code)
        )
        if existing is None:
            return code
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not generate referral code",
    )


def _latest_plan_type(user: User) -> Optional[str]:
    if not user.subscriptions:
        return None
    sub = max(user.subscriptions, key=lambda s: s.id)
    return sub.plan_type


@router.post("/register", response_model=AuthResponse)
async def register(
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    existing = await db.scalar(select(User).where(User.email == body.email.lower()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    referral_code = await _unique_referral_code(db)
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        referral_code=referral_code,
        subscription_status="free",
    )
    db.add(user)
    await db.flush()

    try:
        customer = stripe.Customer.create(
            email=user.email,
            metadata={"user_id": str(user.id)},
        )
        user.stripe_customer_id = customer.id
    except stripe.StripeError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Stripe customer creation failed: {exc.user_message or str(exc)}",
        ) from exc

    db.add(Credit(user_id=user.id, credits_remaining=100, credits_used=0))
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user_id=user.id)


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive",
        )

    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user_id=user.id)


@router.get("/me", response_model=MeResponse)
async def me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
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

    return MeResponse(
        email=user.email,
        subscription_status=user.subscription_status,
        plan_type=_latest_plan_type(user),
        credits_remaining=credit.credits_remaining if credit else 0,
        referral_code=user.referral_code,
        created_at=user.created_at,
    )
