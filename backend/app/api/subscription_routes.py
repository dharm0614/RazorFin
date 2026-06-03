"""Stripe subscription management and webhooks."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional
from uuid import UUID

import httpx
import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.auth import get_current_user
from backend.app.credits_service import reset_gold_credits, sync_user_subscription_status
from backend.app.database import get_db
from backend.app.models import Referral, ReferralCode, Subscription, User
from config import get_settings, settings

logger = logging.getLogger(__name__)

stripe.api_key = settings.stripe_secret_key

router = APIRouter(tags=["subscriptions"])
webhook_router = APIRouter(tags=["webhooks"])

TRIAL_DAYS = 14
ACTIVE_SUBSCRIPTION_STATUSES = frozenset({"active", "trialing"})


def _to_dict(obj: Any) -> dict[str, Any]:
    """Normalize Stripe SDK objects to plain dicts for webhook handlers."""
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return dict(obj)


class CreateSubscriptionRequest(BaseModel):
    plan_type: Literal["gold", "platinum"]
    stripe_payment_method_id: Optional[str] = None
    referral_code: Optional[str] = None


class CreateSubscriptionResponse(BaseModel):
    subscription_id: str
    trial_end: Optional[datetime]
    status: str
    client_secret: Optional[str] = None


class SubscriptionStatusResponse(BaseModel):
    subscription_status: str
    plan_type: Optional[str]
    trial_end: Optional[datetime]
    current_period_end: Optional[datetime]
    credits_remaining: int


class ApplyReferralRequest(BaseModel):
    referral_code: str = Field(min_length=1, max_length=64)


class VerifyAppleReceiptRequest(BaseModel):
    receipt_data: str = Field(min_length=1)
    product_id: str = Field(min_length=1)


class VerifyAppleReceiptResponse(BaseModel):
    success: bool
    plan: str


class CancelResponse(BaseModel):
    status: str
    cancel_at_period_end: bool


def _price_id_for_plan(plan_type: str) -> str:
    cfg = get_settings()
    if plan_type == "gold":
        return cfg.stripe_gold_price_id
    if plan_type == "platinum":
        return cfg.stripe_platinum_price_id
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid plan_type")


def _stripe_ts_to_dt(ts: int | None) -> datetime | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc)


async def _count_active_referrals(session: AsyncSession, referrer_id: UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(Referral)
        .where(Referral.referrer_id == referrer_id, Referral.status == "active")
    )
    return int(result.scalar_one())


def _discount_percent_for_referral_count(count: int) -> float:
    if count >= 3:
        return 50.0
    if count >= 1:
        return 25.0
    return 0.0


async def _create_stripe_coupon(percent_off: float) -> str:
    coupon = stripe.Coupon.create(
        percent_off=percent_off,
        duration="forever",
        name=f"RazorFin referral {int(percent_off)}%",
    )
    return coupon.id


async def _get_or_create_subscription_row(
    session: AsyncSession, user: User
) -> Subscription:
    sub = await session.scalar(
        select(Subscription).where(Subscription.user_id == user.id)
    )
    if sub is None:
        sub = Subscription(user_id=user.id)
        session.add(sub)
        await session.flush()
    return sub


async def _lookup_promo_code(
    session: AsyncSession, referral_code: str
) -> ReferralCode | None:
    trimmed = referral_code.strip()
    if not trimmed:
        return None
    promo = await session.scalar(
        select(ReferralCode).where(ReferralCode.code == trimmed)
    )
    if promo is None:
        promo = await session.scalar(
            select(ReferralCode).where(
                func.upper(ReferralCode.code) == trimmed.upper()
            )
        )
    return promo


def _promo_code_is_valid(promo: ReferralCode) -> None:
    now = datetime.now(timezone.utc)
    if promo.expires_at and promo.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Referral code has expired",
        )
    if promo.max_uses is not None and promo.use_count >= promo.max_uses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Referral code has reached its usage limit",
        )


async def _grant_platinum_promo(
    session: AsyncSession, user: User, promo: ReferralCode
) -> dict[str, Any]:
    _promo_code_is_valid(promo)
    existing = await session.scalar(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.promo.is_(True),
            Subscription.plan_type == "platinum",
            Subscription.status == "active",
        )
    )
    if existing:
        return {
            "platinum_access_granted": True,
            "skip_card_entry": True,
            "plan_type": "platinum",
            "subscription_status": "active",
            "message": "Full Platinum access activated. Welcome to RazorFin.",
        }
    sub_row = await _get_or_create_subscription_row(session, user)
    sub_row.plan_type = "platinum"
    sub_row.status = "active"
    sub_row.amount = 0.0
    sub_row.promo = True
    sub_row.discount_percentage = promo.discount_percent
    sub_row.stripe_subscription_id = None
    sub_row.trial_end = None
    sub_row.current_period_end = None
    await sync_user_subscription_status(session, user, "active")
    promo.use_count += 1
    await session.commit()
    return {
        "platinum_access_granted": True,
        "skip_card_entry": True,
        "plan_type": "platinum",
        "subscription_status": "active",
        "message": "Full Platinum access activated. Welcome to RazorFin.",
    }


async def _lookup_referrer(
    session: AsyncSession, referral_code: str
) -> User | None:
    return await session.scalar(
        select(User).where(User.referral_code == referral_code.strip().upper())
    )


async def _create_referral_record(
    session: AsyncSession,
    referrer_id: UUID,
    referred_id: UUID,
) -> Referral | None:
    if referrer_id == referred_id:
        return None

    existing = await session.scalar(
        select(Referral).where(Referral.referred_id == referred_id)
    )
    if existing:
        return existing

    referral = Referral(
        referrer_id=referrer_id,
        referred_id=referred_id,
        status="pending",
        discount_applied=False,
    )
    session.add(referral)
    await session.flush()
    return referral


async def _referrer_discount_coupon(session: AsyncSession, referrer_id: UUID) -> str | None:
    active_count = await _count_active_referrals(session, referrer_id)
    percent = _discount_percent_for_referral_count(active_count)
    if percent <= 0:
        return None
    return await _create_stripe_coupon(percent)


async def _apply_referral_discount_to_stripe_sub(
    stripe_subscription_id: str,
    coupon_id: str,
) -> None:
    stripe.Subscription.modify(stripe_subscription_id, coupon=coupon_id)


@router.post("/create", response_model=CreateSubscriptionResponse)
async def create_subscription(
    body: CreateSubscriptionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreateSubscriptionResponse:
    if not user.stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Stripe customer not found for user",
        )

    if body.stripe_payment_method_id:
        try:
            stripe.PaymentMethod.attach(
                body.stripe_payment_method_id,
                customer=user.stripe_customer_id,
            )
            stripe.Customer.modify(
                user.stripe_customer_id,
                invoice_settings={
                    "default_payment_method": body.stripe_payment_method_id
                },
            )
        except stripe.StripeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment method error: {exc.user_message or str(exc)}",
            ) from exc

    if body.referral_code:
        promo = await _lookup_promo_code(db, body.referral_code)
        if promo is not None and promo.is_free and promo.gives_platinum:
            result = await _grant_platinum_promo(db, user, promo)
            return CreateSubscriptionResponse(
                subscription_id="promo",
                trial_end=None,
                status=result["subscription_status"],
                client_secret=None,
            )

    coupon_id: str | None = None
    referrer: User | None = None
    if body.referral_code:
        referrer = await _lookup_referrer(db, body.referral_code)
        if referrer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referral code not found",
            )
        await _create_referral_record(db, referrer.id, user.id)
        user.referred_by = referrer.id
        active_count = await _count_active_referrals(db, referrer.id)
        percent = _discount_percent_for_referral_count(active_count + 1)
        if percent > 0:
            coupon_id = await _create_stripe_coupon(percent)

    price_id = _price_id_for_plan(body.plan_type)
    create_params: dict[str, Any] = {
        "customer": user.stripe_customer_id,
        "items": [{"price": price_id}],
        "trial_period_days": TRIAL_DAYS,
        "metadata": {
            "user_id": str(user.id),
            "plan_type": body.plan_type,
        },
        "expand": ["latest_invoice.payment_intent", "pending_setup_intent"],
    }
    if coupon_id:
        create_params["coupon"] = coupon_id

    try:
        stripe_sub = stripe.Subscription.create(**create_params)
    except stripe.StripeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Subscription creation failed: {exc.user_message or str(exc)}",
        ) from exc

    stripe_sub_dict = _to_dict(stripe_sub)
    sub_row = await _get_or_create_subscription_row(db, user)
    sub_row.stripe_subscription_id = stripe_sub_dict["id"]
    sub_row.plan_type = body.plan_type
    sub_row.status = stripe_sub_dict.get("status")
    sub_row.trial_end = _stripe_ts_to_dt(stripe_sub_dict.get("trial_end"))
    sub_row.current_period_end = _stripe_ts_to_dt(
        stripe_sub_dict.get("current_period_end")
    )
    if referrer and coupon_id:
        sub_row.discount_percentage = _discount_percent_for_referral_count(
            await _count_active_referrals(db, referrer.id) + 1
        )
        referral = await db.scalar(
            select(Referral).where(Referral.referred_id == user.id)
        )
        if referral:
            referral.discount_applied = True

    await sync_user_subscription_status(db, user, stripe_sub_dict.get("status", "trialing"))
    await db.commit()

    client_secret: str | None = None
    latest_invoice = stripe_sub_dict.get("latest_invoice")
    if latest_invoice:
        latest_invoice = _to_dict(latest_invoice)
        payment_intent = latest_invoice.get("payment_intent")
        if payment_intent:
            client_secret = _to_dict(payment_intent).get("client_secret")
    pending_setup = stripe_sub_dict.get("pending_setup_intent")
    if pending_setup and not client_secret:
        client_secret = _to_dict(pending_setup).get("client_secret")

    return CreateSubscriptionResponse(
        subscription_id=stripe_sub_dict["id"],
        trial_end=sub_row.trial_end,
        status=stripe_sub_dict.get("status", "trialing"),
        client_secret=client_secret,
    )


def _plan_from_product_id(product_id: str) -> str:
    if "gold" in product_id.lower():
        return "gold"
    if "platinum" in product_id.lower():
        return "platinum"
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown product_id")


async def _verify_receipt_with_apple(receipt_data: str) -> dict[str, Any] | None:
    shared_secret = get_settings().apple_shared_secret or os.getenv("APPLE_SHARED_SECRET")
    if not shared_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Apple shared secret not configured",
        )

    payload = {
        "receipt-data": receipt_data,
        "password": shared_secret,
        "exclude-old-transactions": True,
    }

    for url in (
        "https://buy.itunes.apple.com/verifyReceipt",
        "https://sandbox.itunes.apple.com/verifyReceipt",
    ):
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload)
            data = response.json()
            if data.get("status") == 0:
                return data
            if data.get("status") == 21007 and "sandbox" not in url:
                continue
    return None


@router.post("/verify-apple-receipt", response_model=VerifyAppleReceiptResponse)
async def verify_apple_receipt(
    body: VerifyAppleReceiptRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VerifyAppleReceiptResponse:
    data = await _verify_receipt_with_apple(body.receipt_data)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid receipt")

    plan = _plan_from_product_id(body.product_id)
    latest_info = data.get("latest_receipt_info") or []
    if isinstance(latest_info, dict):
        latest_info = [latest_info]
    receipt_entry = latest_info[0] if latest_info else {}
    original_transaction_id = receipt_entry.get("original_transaction_id", "")

    expires_ms = receipt_entry.get("expires_date_ms")
    if expires_ms:
        current_period_end = datetime.fromtimestamp(int(expires_ms) / 1000, tz=timezone.utc)
    else:
        current_period_end = datetime.now(timezone.utc) + timedelta(days=30)

    is_trial = receipt_entry.get("is_trial_period") == "true"
    now = datetime.now(timezone.utc)
    trial_end = now + timedelta(days=TRIAL_DAYS) if is_trial else None
    sub_status = "trialing" if is_trial else "active"

    sub_row = await _get_or_create_subscription_row(db, current_user)
    sub_row.plan_type = plan
    sub_row.status = sub_status
    sub_row.trial_end = trial_end
    sub_row.current_period_end = current_period_end
    sub_row.apple_original_transaction_id = original_transaction_id or None

    await sync_user_subscription_status(db, current_user, sub_status)

    if not is_trial:
        from backend.services.referral_service import complete_referral

        await complete_referral(db, current_user.id)

    await db.commit()

    return VerifyAppleReceiptResponse(success=True, plan=plan)


@router.get("/status", response_model=SubscriptionStatusResponse)
async def subscription_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionStatusResponse:
    result = await db.execute(
        select(User)
        .where(User.id == user.id)
        .options(selectinload(User.credits), selectinload(User.subscriptions))
    )
    user = result.scalar_one()
    sub = max(user.subscriptions, key=lambda s: s.id) if user.subscriptions else None
    credits = user.credits.credits_remaining if user.credits else 0

    return SubscriptionStatusResponse(
        subscription_status=user.subscription_status,
        plan_type=sub.plan_type if sub else None,
        trial_end=sub.trial_end if sub else None,
        current_period_end=sub.current_period_end if sub else None,
        credits_remaining=credits,
    )


@router.post("/cancel", response_model=CancelResponse)
async def cancel_subscription(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CancelResponse:
    sub_row = await db.scalar(
        select(Subscription).where(Subscription.user_id == user.id)
    )
    if not sub_row or not sub_row.stripe_subscription_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active subscription found",
        )

    try:
        stripe.Subscription.modify(
            sub_row.stripe_subscription_id,
            cancel_at_period_end=True,
        )
    except stripe.StripeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cancellation failed: {exc.user_message or str(exc)}",
        ) from exc

    sub_row.status = "cancel_at_period_end"
    await db.commit()

    return CancelResponse(status="cancel_at_period_end", cancel_at_period_end=True)


async def apply_referral_for_user(
    db: AsyncSession,
    user: User,
    referral_code: str,
) -> dict[str, Any]:
    """Apply a referral code for an authenticated user."""
    promo = await _lookup_promo_code(db, referral_code)
    if promo is not None:
        if promo.is_free and promo.gives_platinum:
            return await _grant_platinum_promo(db, user, promo)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This referral code cannot be applied here",
        )

    referrer = await _lookup_referrer(db, referral_code)
    if referrer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Referral code not found",
        )
    if referrer.id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot use your own referral code",
        )

    referral = await _create_referral_record(db, referrer.id, user.id)
    user.referred_by = referrer.id

    sub_row = await db.scalar(
        select(Subscription).where(Subscription.user_id == user.id)
    )
    percent = 0.0
    if not sub_row or not sub_row.stripe_subscription_id:
        await db.commit()
        return {
            "referral_created": True,
            "discount_applied": False,
            "discount_percentage": percent,
            "message": "Referral recorded; discount applies when subscription is created",
        }

    percent = _discount_percent_for_referral_count(
        await _count_active_referrals(db, referrer.id) + 1
    )
    if percent > 0:
        coupon_id = await _create_stripe_coupon(percent)
        await _apply_referral_discount_to_stripe_sub(
            sub_row.stripe_subscription_id, coupon_id
        )
        sub_row.discount_percentage = percent
        if referral:
            referral.discount_applied = True

    referrer_sub = await db.scalar(
        select(Subscription).where(Subscription.user_id == referrer.id)
    )
    if referrer_sub and referrer_sub.stripe_subscription_id:
        referrer_coupon = await _referrer_discount_coupon(db, referrer.id)
        if referrer_coupon:
            await _apply_referral_discount_to_stripe_sub(
                referrer_sub.stripe_subscription_id, referrer_coupon
            )
            referrer_sub.discount_percentage = _discount_percent_for_referral_count(
                await _count_active_referrals(db, referrer.id)
            )

    await db.commit()
    return {
        "referral_created": True,
        "discount_applied": percent > 0,
        "discount_percentage": percent,
    }


@router.post("/apply-referral")
async def apply_referral(
    body: ApplyReferralRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    code = body.referral_code.strip().upper()
    if code.startswith("RAZOR"):
        from backend.services.referral_service import apply_referral_code

        result = await apply_referral_code(db, user.id, code)
        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result["error"],
            )
        return result
    return await apply_referral_for_user(db, user, body.referral_code)


async def _update_subscription_from_stripe(
    db: AsyncSession,
    stripe_sub: dict[str, Any],
) -> None:
    user_id_str = stripe_sub.get("metadata", {}).get("user_id")
    if not user_id_str:
        customer_id = stripe_sub.get("customer")
        user = await db.scalar(
            select(User).where(User.stripe_customer_id == customer_id)
        )
    else:
        user = await db.get(User, UUID(user_id_str))

    if not user:
        logger.warning("No user for Stripe subscription %s", stripe_sub.get("id"))
        return

    sub_row = await _get_or_create_subscription_row(db, user)
    sub_row.stripe_subscription_id = stripe_sub["id"]
    plan_type = stripe_sub.get("metadata", {}).get("plan_type")
    if plan_type:
        sub_row.plan_type = plan_type
    elif stripe_sub.get("items", {}).get("data"):
        price_id = stripe_sub["items"]["data"][0]["price"]["id"]
        cfg = get_settings()
        if price_id == cfg.stripe_gold_price_id:
            sub_row.plan_type = "gold"
        elif price_id == cfg.stripe_platinum_price_id:
            sub_row.plan_type = "platinum"

    sub_row.status = stripe_sub.get("status")
    sub_row.trial_end = _stripe_ts_to_dt(stripe_sub.get("trial_end"))
    sub_row.current_period_end = _stripe_ts_to_dt(stripe_sub.get("current_period_end"))
    await sync_user_subscription_status(db, user, stripe_sub.get("status", "free"))


@webhook_router.post("/stripe")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    if not sig_header:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing stripe-signature header",
        )

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, get_settings().stripe_webhook_secret
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payload",
        ) from exc
    except stripe.SignatureVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid signature",
        ) from exc

    event_type = event["type"]
    data_object = _to_dict(event["data"]["object"])

    if event_type == "customer.subscription.created":
        await _update_subscription_from_stripe(db, data_object)
        user_id_str = data_object.get("metadata", {}).get("user_id")
        if user_id_str:
            user = await db.get(User, UUID(user_id_str))
            if user:
                await sync_user_subscription_status(db, user, "trialing")

    elif event_type == "customer.subscription.updated":
        await _update_subscription_from_stripe(db, data_object)

    elif event_type == "customer.subscription.deleted":
        await _update_subscription_from_stripe(db, data_object)
        customer_id = data_object.get("customer")
        user = await db.scalar(
            select(User).where(User.stripe_customer_id == customer_id)
        )
        if user:
            user.subscription_status = "cancelled"
            user.is_active = False
            sub_row = await db.scalar(
                select(Subscription).where(Subscription.user_id == user.id)
            )
            if sub_row:
                sub_row.status = "cancelled"

    elif event_type == "invoice.payment_succeeded":
        customer_id = data_object.get("customer")
        user = await db.scalar(
            select(User).where(User.stripe_customer_id == customer_id)
        )
        if user:
            await sync_user_subscription_status(db, user, "active")
            sub_row = await db.scalar(
                select(Subscription).where(Subscription.user_id == user.id)
            )
            if sub_row:
                sub_row.status = "active"

            referral = await db.scalar(
                select(Referral).where(Referral.referred_id == user.id)
            )
            if referral and referral.status != "active":
                referral.status = "active"
                referrer = await db.get(User, referral.referrer_id)
                if referrer:
                    referrer_sub = await db.scalar(
                        select(Subscription).where(
                            Subscription.user_id == referrer.id
                        )
                    )
                    if referrer_sub and referrer_sub.stripe_subscription_id:
                        coupon_id = await _referrer_discount_coupon(
                            db, referrer.id
                        )
                        if coupon_id:
                            await _apply_referral_discount_to_stripe_sub(
                                referrer_sub.stripe_subscription_id, coupon_id
                            )

            await reset_gold_credits(db, user.id)

    elif event_type == "invoice.payment_failed":
        customer_id = data_object.get("customer")
        user = await db.scalar(
            select(User).where(User.stripe_customer_id == customer_id)
        )
        if user:
            await sync_user_subscription_status(db, user, "past_due")
            sub_row = await db.scalar(
                select(Subscription).where(Subscription.user_id == user.id)
            )
            if sub_row:
                sub_row.status = "past_due"

    elif event_type == "customer.subscription.trial_will_end":
        logger.info(
            "Trial ending soon for subscription %s customer %s",
            data_object.get("id"),
            data_object.get("customer"),
        )

    await db.commit()
    return {"status": "ok"}
