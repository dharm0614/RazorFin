"""Authentication API routes."""

from __future__ import annotations

import logging
import secrets
import string
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.account_deletion import delete_user_account
from backend.app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.app.credits_service import get_or_create_credits
from backend.app.database import get_db
from backend.app.email_service import (
    send_password_reset_email,
    send_verification_email,
    send_welcome_email,
    verification_error_page,
    verification_success_page,
)
from backend.app.api.portfolio_routes import seed_starter_portfolio_for_user
from backend.app.models import Credit, DeviceToken, Portfolio, Subscription, User
from backend.app.password_reset_pages import get_reset_password_html
from backend.app.reviewer import (
    APP_DEEP_LINK_EMAIL_VERIFIED,
    is_bypass_user,
    is_bypass_verification_email,
)
from config import settings

stripe.api_key = settings.stripe_secret_key

router = APIRouter(tags=["auth"])
logger = logging.getLogger(__name__)

_REFERRAL_ALPHABET = string.ascii_uppercase + string.digits


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    date_of_birth: date
    agreed_to_terms: bool = False

    @model_validator(mode="after")
    def require_terms_agreement(self) -> "RegisterRequest":
        if not self.agreed_to_terms:
            raise ValueError("You must agree to the Terms of Service and Privacy Policy")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)

    @model_validator(mode="after")
    def resolve_password(self) -> "ResetPasswordRequest":
        resolved = self.new_password or self.password
        if not resolved or len(resolved) < 8:
            raise ValueError("Password must be at least 8 characters")
        self.password = resolved
        return self


class AuthResponse(BaseModel):
    access_token: str
    user_id: UUID
    token_type: str = "bearer"
    email_verified: bool


class MeResponse(BaseModel):
    email: str
    first_name: Optional[str]
    last_name: Optional[str]
    email_verified: bool
    subscription_status: str
    plan_type: Optional[str]
    has_active_subscription: bool
    credits_remaining: int
    referral_code: Optional[str]
    plaid_connected: bool
    created_at: datetime


class VerificationStatusResponse(BaseModel):
    email_verified: bool


class VerifyEmailResponse(BaseModel):
    email_verified: bool
    message: str


class RegisterDeviceRequest(BaseModel):
    expo_token: str = Field(min_length=1)
    device_token: str = Field(min_length=1)
    platform: str = Field(min_length=2, max_length=50)
    app_version: Optional[str] = None


class RegisterDeviceResponse(BaseModel):
    success: bool
    message: str


def _generate_referral_code() -> str:
    suffix = "".join(secrets.choice(_REFERRAL_ALPHABET) for _ in range(6))
    return f"RAZOR{suffix}"


def _generate_verification_token() -> str:
    return secrets.token_urlsafe(32)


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
    if is_bypass_user(user):
        return "platinum"
    if not user.subscriptions:
        return None
    sub = max(user.subscriptions, key=lambda s: s.id)
    return sub.plan_type


def _effective_email_verified(user: User) -> bool:
    if is_bypass_user(user):
        return True
    return user.email_verified


def _effective_subscription_status(user: User) -> str:
    if is_bypass_user(user):
        return "active"
    return user.subscription_status


def _has_active_subscription(user: User) -> bool:
    if is_bypass_user(user):
        return True
    status = _effective_subscription_status(user).lower()
    if status in ("active", "trialing"):
        return True
    plan = (_latest_plan_type(user) or "").lower()
    return plan in ("gold", "platinum") and status == "active"


def _public_base_url(request: Request) -> str:
    configured = settings.app_public_url
    if configured and configured.strip():
        return configured.strip().rstrip("/")
    host = request.headers.get("host")
    if host:
        return f"{request.url.scheme}://{host}".rstrip("/")
    return str(request.base_url).rstrip("/")


async def _issue_verification_email(user: User, request: Request) -> None:
    user.email_verification_token = _generate_verification_token()
    send_verification_email(
        to_email=user.email,
        first_name=user.first_name or "there",
        token=user.email_verification_token,
        public_base_url=_public_base_url(request),
    )


@router.post("/register", response_model=AuthResponse)
async def register(
    body: RegisterRequest,
    request: Request,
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
        first_name=body.first_name.strip(),
        last_name=body.last_name.strip(),
        date_of_birth=body.date_of_birth,
        password_hash=hash_password(body.password),
        referral_code=referral_code,
        subscription_status="free",
        email_verified=False,
        agreed_to_terms=True,
        agreed_to_terms_at=datetime.now(timezone.utc),
        terms_version="2026-06",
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

    if is_bypass_verification_email(user.email):
        user.email_verified = True
        user.email_verification_token = None
    else:
        await _issue_verification_email(user, request)
    db.add(Credit(user_id=user.id, credits_remaining=100, credits_used=0))
    await seed_starter_portfolio_for_user(db, user.id)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return AuthResponse(
        access_token=token,
        user_id=user.id,
        email_verified=_effective_email_verified(user),
    )


_FORGOT_PASSWORD_MESSAGE = (
    "If an account exists for that email, we sent a password reset link."
)


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Generate a reset token and email a link (always returns the same message)."""
    try:
        user = await db.scalar(select(User).where(User.email == body.email.lower()))
        if user is not None and user.password_hash and user.is_active:
            token = _generate_verification_token()
            user.reset_token = token
            user.reset_token_expires = datetime.now(timezone.utc) + timedelta(hours=1)
            await db.commit()
            send_password_reset_email(
                to_email=user.email,
                first_name=user.first_name or "there",
                token=token,
                public_base_url=_public_base_url(request),
            )
    except Exception as exc:
        logger.exception("forgot-password failed for %s: %s", body.email, exc)
        await db.rollback()
    return {"message": _FORGOT_PASSWORD_MESSAGE}


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Set a new password using a valid reset token."""
    user = await db.scalar(select(User).where(User.reset_token == body.token))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link",
        )
    expires = user.reset_token_expires
    if expires is None or expires < datetime.now(timezone.utc):
        user.reset_token = None
        user.reset_token_expires = None
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link",
        )

    user.password_hash = hash_password(body.password)
    user.reset_token = None
    user.reset_token_expires = None
    await db.commit()
    return {"message": "Password updated successfully"}


@router.get("/reset-password")
async def reset_password_page(token: str = Query(..., min_length=10)) -> HTMLResponse:
    """In-browser password reset form (opened from the email link)."""
    return HTMLResponse(content=get_reset_password_html(token))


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
    return AuthResponse(
        access_token=token,
        user_id=user.id,
        email_verified=_effective_email_verified(user),
    )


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

    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    plaid_connected = bool(portfolio and portfolio.plaid_access_token)

    return MeResponse(
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        email_verified=_effective_email_verified(user),
        subscription_status=_effective_subscription_status(user),
        plan_type=_latest_plan_type(user),
        has_active_subscription=_has_active_subscription(user),
        credits_remaining=credit.credits_remaining if credit else 0,
        referral_code=user.referral_code,
        plaid_connected=plaid_connected,
        created_at=user.created_at,
    )


@router.get("/verification-status", response_model=VerificationStatusResponse)
async def verification_status(
    user: User = Depends(get_current_user),
) -> VerificationStatusResponse:
    return VerificationStatusResponse(email_verified=_effective_email_verified(user))


@router.post("/resend-verification")
async def resend_verification(
    request: Request,
    current: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    user = await db.get(User, current.id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.email_verified or is_bypass_verification_email(user.email):
        return {"message": "Email already verified"}

    await _issue_verification_email(user, request)
    await db.commit()
    return {"message": "Verification email sent"}


@router.post("/register-device", response_model=RegisterDeviceResponse)
async def register_device(
    body: RegisterDeviceRequest,
    current: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RegisterDeviceResponse:
    platform_raw = body.platform.strip().lower()
    if platform_raw in ("ios", "iphone", "apple"):
        platform = "iOS"
    elif platform_raw == "android":
        platform = "Android"
    else:
        platform = body.platform.strip()

    existing = await db.scalar(
        select(DeviceToken).where(
            DeviceToken.user_id == current.id,
            DeviceToken.platform == platform,
        )
    )
    now = datetime.now(timezone.utc)
    if existing:
        existing.expo_token = body.expo_token.strip()
        existing.device_token = body.device_token.strip()
        existing.token = body.device_token.strip()
        existing.app_version = body.app_version
        existing.updated_at = now
    else:
        db.add(
            DeviceToken(
                user_id=current.id,
                expo_token=body.expo_token.strip(),
                device_token=body.device_token.strip(),
                token=body.device_token.strip(),
                platform=platform,
                app_version=body.app_version,
                updated_at=now,
            )
        )
    await db.commit()
    return RegisterDeviceResponse(success=True, message="Device registered")


@router.delete("/account")
async def delete_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool | str]:
    """Permanently delete user account and all associated data."""
    user = await db.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    await delete_user_account(db, user)
    return {"success": True, "message": "Account permanently deleted"}


@router.get("/verify-email")
async def verify_email(
    token: str = Query(..., min_length=10),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    user = await db.scalar(
        select(User).where(User.email_verification_token == token)
    )
    if user is None:
        return HTMLResponse(
            content=verification_error_page(
                message="Invalid or expired verification link.",
            ),
            status_code=400,
        )

    already_verified = user.email_verified
    if not already_verified:
        user.email_verified = True
        user.email_verification_token = None
        await db.commit()
        send_welcome_email(
            to_email=user.email,
            first_name=user.first_name or "there",
        )
    else:
        user.email_verification_token = None
        await db.commit()

    return HTMLResponse(
        content=verification_success_page(deep_link=APP_DEEP_LINK_EMAIL_VERIFIED),
        status_code=200,
    )
