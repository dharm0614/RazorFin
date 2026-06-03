"""User-to-user referral codes (RAZOR*) and free-month credits."""

from __future__ import annotations

import logging
import secrets
import string
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Referral, User

logger = logging.getLogger(__name__)

_REFERRAL_PREFIX = "RAZOR"
_REFERRAL_ALPHABET = string.ascii_uppercase + string.digits
_REFERRAL_LINK_BASE = "https://razorfin.app/join"


def generate_referral_code() -> str:
    """Generate a unique referral code like RAZOR4K9XM."""
    suffix = "".join(secrets.choice(_REFERRAL_ALPHABET) for _ in range(6))
    return f"{_REFERRAL_PREFIX}{suffix}"


def _referral_link(code: str) -> str:
    return f"{_REFERRAL_LINK_BASE}/{code}"


def _is_subscriber_code(code: str) -> bool:
    return code.strip().upper().startswith(_REFERRAL_PREFIX)


async def _add_referral_credit(conn: AsyncSession, user_id: UUID, months: int) -> None:
    await conn.execute(
        text(
            """
            INSERT INTO referral_credits (user_id, months_credited)
            VALUES (:user_id, :months)
            ON CONFLICT (user_id) DO UPDATE SET
                months_credited = referral_credits.months_credited + :months,
                updated_at = NOW()
            """
        ),
        {"user_id": str(user_id), "months": months},
    )


async def get_or_create_referral_code(db: AsyncSession, user_id: UUID) -> str:
    """Get existing RAZOR referral code or create one for a user."""
    user = await db.get(User, user_id)
    if user is None:
        raise ValueError("User not found")

    existing = (user.referral_code or "").strip().upper()
    if existing.startswith(_REFERRAL_PREFIX):
        return existing

    while True:
        code = generate_referral_code()
        taken = await db.scalar(
            select(User.id).where(func.upper(User.referral_code) == code)
        )
        if taken is None:
            user.referral_code = code
            await db.flush()
            return code


async def apply_referral_code(
    db: AsyncSession, referee_user_id: UUID, code: str
) -> dict:
    """
    Apply a RAZOR referral code for a new subscriber.
    Referee receives one extra free month credit immediately.
    """
    code_upper = code.strip().upper()
    if not _is_subscriber_code(code_upper):
        return {"success": False, "error": "Invalid referral code"}

    referrer = await db.scalar(
        select(User).where(func.upper(User.referral_code) == code_upper)
    )
    if referrer is None:
        return {"success": False, "error": "Invalid referral code"}

    if referrer.id == referee_user_id:
        return {"success": False, "error": "Cannot refer yourself"}

    existing = await db.scalar(
        select(Referral).where(Referral.referred_id == referee_user_id)
    )
    if existing is not None:
        return {"success": False, "error": "Referral code already used"}

    referral = Referral(
        referrer_id=referrer.id,
        referred_id=referee_user_id,
        status="pending",
        code=code_upper,
        referrer_credited=False,
        referee_credited=False,
        discount_applied=False,
    )
    db.add(referral)
    await db.flush()

    await _add_referral_credit(db, referee_user_id, 1)
    referral.referee_credited = True
    await db.flush()

    logger.info(
        "Referral applied: %s | referrer=%s | referee=%s",
        code_upper,
        referrer.id,
        referee_user_id,
    )
    return {"success": True, "referrer_id": str(referrer.id)}


async def complete_referral(db: AsyncSession, referee_user_id: UUID) -> bool:
    """
    Called when a referee makes their first payment after trial.
    Awards the referrer one free month credit.
    """
    referral = await db.scalar(
        select(Referral).where(
            Referral.referred_id == referee_user_id,
            Referral.status == "pending",
            Referral.referrer_credited.is_(False),
        )
    )
    if referral is None:
        return False

    await _add_referral_credit(db, referral.referrer_id, 1)
    referral.status = "completed"
    referral.referrer_credited = True
    referral.completed_at = datetime.now(timezone.utc)
    await db.flush()

    logger.info(
        "Referral completed: referrer=%s credited 1 month",
        referral.referrer_id,
    )
    return True


async def get_referral_stats(db: AsyncSession, user_id: UUID) -> dict:
    """Referral code, link, counts, and credit balance for a user."""
    code = await get_or_create_referral_code(db, user_id)

    total = await db.scalar(
        select(func.count())
        .select_from(Referral)
        .where(Referral.referrer_id == user_id)
    )
    completed = await db.scalar(
        select(func.count())
        .select_from(Referral)
        .where(Referral.referrer_id == user_id, Referral.status == "completed")
    )
    pending = await db.scalar(
        select(func.count())
        .select_from(Referral)
        .where(Referral.referrer_id == user_id, Referral.status == "pending")
    )

    credits_row = (
        await db.execute(
            text(
                """
                SELECT months_credited, months_used
                FROM referral_credits
                WHERE user_id = :user_id
                """
            ),
            {"user_id": str(user_id)},
        )
    ).fetchone()

    months_credited = 0
    months_available = 0
    if credits_row:
        months_credited = int(credits_row.months_credited or 0)
        months_used = int(credits_row.months_used or 0)
        months_available = max(0, months_credited - months_used)

    return {
        "code": code,
        "referral_link": _referral_link(code),
        "total_referrals": int(total or 0),
        "completed_referrals": int(completed or 0),
        "pending_referrals": int(pending or 0),
        "months_credited": months_credited,
        "months_available": months_available,
    }
