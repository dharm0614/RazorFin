"""Subscriber referral program API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.models import User
from backend.services.referral_service import (
    apply_referral_code,
    get_or_create_referral_code,
    get_referral_stats,
)
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/referral", tags=["referral"])


class ApplyReferralCodeRequest(BaseModel):
    code: str = Field(min_length=4, max_length=12)


@router.get("/stats")
async def get_my_referral_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get the current user's referral code, stats, and credits."""
    stats = await get_referral_stats(db, current_user.id)
    await db.commit()
    return stats


@router.post("/apply")
async def apply_code(
    body: ApplyReferralCodeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Apply a RAZOR referral code to the current user's account."""
    result = await apply_referral_code(db, current_user.id, body.code)
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["error"],
        )
    await db.commit()
    return result


@router.get("/code")
async def get_my_code(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get or create the current user's referral code."""
    code = await get_or_create_referral_code(db, current_user.id)
    await db.commit()
    return {
        "code": code,
        "referral_link": f"https://razorfin.app/join/{code}",
    }
