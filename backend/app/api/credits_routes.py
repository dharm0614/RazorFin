"""Credit balance API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.credits_service import deduct_credit, get_or_create_credits, reset_gold_credits
from backend.app.database import get_db
from backend.app.models import User
from config import settings

router = APIRouter(tags=["credits"])


class CreditsBalanceResponse(BaseModel):
    credits_remaining: int
    credits_used: int
    rollover_credits: int
    billing_period: Optional[datetime]


class DeductRequest(BaseModel):
    user_id: UUID


class DeductResponse(BaseModel):
    credits_remaining: int
    credits_used: int


class ResetRequest(BaseModel):
    user_id: UUID


class ResetResponse(BaseModel):
    credits_remaining: int
    rollover_credits: int
    reset: bool


def _verify_internal_key(x_internal_key: str | None = Header(None)) -> None:
    expected = settings.internal_api_key or settings.jwt_secret
    if not x_internal_key or x_internal_key != expected:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal API key",
        )


@router.get("/balance", response_model=CreditsBalanceResponse)
async def credits_balance(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreditsBalanceResponse:
    credit = await get_or_create_credits(db, user.id)
    await db.commit()
    return CreditsBalanceResponse(
        credits_remaining=credit.credits_remaining,
        credits_used=credit.credits_used,
        rollover_credits=credit.rollover_credits,
        billing_period=credit.billing_period,
    )


@router.post("/deduct", response_model=DeductResponse)
async def deduct_credits(
    body: DeductRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(_verify_internal_key),
) -> DeductResponse:
    credit = await deduct_credit(db, body.user_id)
    await db.commit()
    return DeductResponse(
        credits_remaining=credit.credits_remaining,
        credits_used=credit.credits_used,
    )


@router.post("/reset", response_model=ResetResponse)
async def reset_credits(
    body: ResetRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(_verify_internal_key),
) -> ResetResponse:
    credit = await reset_gold_credits(db, body.user_id)
    await db.commit()
    if credit is None:
        existing = await get_or_create_credits(db, body.user_id)
        await db.commit()
        return ResetResponse(
            credits_remaining=existing.credits_remaining,
            rollover_credits=existing.rollover_credits,
            reset=False,
        )
    return ResetResponse(
        credits_remaining=credit.credits_remaining,
        rollover_credits=credit.rollover_credits,
        reset=True,
    )
