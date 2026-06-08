"""
Phase 7 integration tests: auth, credits, Plaid, Stripe subscriptions.

Run from project root:
  python -m backend.app.api.test_phase7
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sys
import time
from typing import Any
from uuid import UUID

import stripe
from httpx import ASGITransport, AsyncClient
from jose import jwt
from sqlalchemy import delete, select

from backend.app.auth import ALGORITHM
from backend.app.database import AsyncSessionLocal, engine
from backend.app.main import app
from backend.app.models import (
    Credit,
    Holding,
    Portfolio,
    Referral,
    Subscription,
    User,
)
from config import get_settings, settings

stripe.api_key = settings.stripe_secret_key

TEST_EMAIL_1 = "test@razorfin.app"
TEST_EMAIL_2 = "test2@razorfin.app"
TEST_PASSWORD = "TestPass123!"
REGISTER_BODY = {
    "email": TEST_EMAIL_1,
    "password": TEST_PASSWORD,
    "first_name": "Test",
    "last_name": "User",
    "date_of_birth": "1990-06-15",
    "agreed_to_terms": True,
}
REGISTER_BODY_2 = {
    "email": TEST_EMAIL_2,
    "password": TEST_PASSWORD,
    "first_name": "Test",
    "last_name": "Two",
    "date_of_birth": "1992-03-20",
    "agreed_to_terms": True,
}
TEST_RESULTS: dict[str, bool] = {}
TEST_ERRORS: dict[str, str] = {}


def _pass(name: str, ok: bool, error: str = "") -> None:
    TEST_RESULTS[name] = ok
    if not ok:
        TEST_ERRORS[name] = error
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}")
    if error:
        print(f"         {error}")


def _ensure_stripe_gold_price() -> None:
    """Use a real Stripe price ID when .env placeholders are invalid."""
    import os

    try:
        stripe.Price.retrieve(settings.stripe_gold_price_id)
        return
    except stripe.StripeError:
        pass

    price = stripe.Price.create(
        unit_amount=999,
        currency="usd",
        recurring={"interval": "month"},
        product_data={"name": "RazorFin Gold (test)"},
    )
    os.environ["STRIPE_GOLD_PRICE_ID"] = price.id
    get_settings.cache_clear()


def _stripe_signature(payload: str, secret: str) -> str:
    timestamp = int(time.time())
    signed_payload = f"{timestamp}.{payload}"
    sig = hmac.new(
        secret.encode("utf-8"),
        signed_payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={sig}"


async def _cleanup_users(emails: list[str]) -> None:
    async with AsyncSessionLocal() as session:
        for email in emails:
            user = await session.scalar(select(User).where(User.email == email))
            if not user:
                continue
            if user.stripe_customer_id:
                try:
                    stripe.Customer.delete(user.stripe_customer_id)
                except stripe.StripeError:
                    pass
            sub = await session.scalar(
                select(Subscription).where(Subscription.user_id == user.id)
            )
            if sub and sub.stripe_subscription_id:
                try:
                    stripe.Subscription.delete(sub.stripe_subscription_id)
                except stripe.StripeError:
                    pass
            await session.execute(delete(User).where(User.id == user.id))
        await session.commit()


async def run_tests() -> None:
    print("\n=== RazorFin Phase 7 Tests ===\n")
    await _cleanup_users([TEST_EMAIL_1, TEST_EMAIL_2])

    token_1: str | None = None
    user_id_1: UUID | None = None
    referral_code_1: str | None = None
    stripe_customer_id: str | None = None

    transport = ASGITransport(app=app)
    internal_headers = {"X-Internal-Key": settings.internal_api_key or settings.jwt_secret}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Test 1 — Registration
        try:
            resp = await client.post("/auth/register", json=REGISTER_BODY)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

            data = resp.json()
            token_1 = data["access_token"]
            user_id_1 = UUID(data["user_id"])

            async with AsyncSessionLocal() as session:
                user = await session.scalar(
                    select(User).where(User.email == TEST_EMAIL_1)
                )
                credit = await session.scalar(
                    select(Credit).where(Credit.user_id == user_id_1)
                )
                ok = (
                    user is not None
                    and user.stripe_customer_id is not None
                    and user.referral_code
                    and len(user.referral_code) == 8
                    and credit is not None
                    and credit.credits_remaining == 100
                    and token_1
                )
                if user:
                    referral_code_1 = user.referral_code
                    stripe_customer_id = user.stripe_customer_id
            _pass("Test 1 — Registration", ok, "" if ok else "User/Stripe/credits check failed")
        except Exception as exc:
            _pass("Test 1 — Registration", False, str(exc))

        auth_headers = {"Authorization": f"Bearer {token_1}"} if token_1 else {}

        # Test 2 — Login
        try:
            resp = await client.post(
                "/auth/login",
                json={"email": TEST_EMAIL_1, "password": TEST_PASSWORD},
            )
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            data = resp.json()
            payload = jwt.decode(
                data["access_token"], settings.jwt_secret, algorithms=[ALGORITHM]
            )
            ok = payload["sub"] == str(user_id_1)
            token_1 = data["access_token"]
            auth_headers = {"Authorization": f"Bearer {token_1}"}
            _pass("Test 2 — Login", ok, "" if ok else "JWT sub mismatch")
        except Exception as exc:
            _pass("Test 2 — Login", False, str(exc))

        # Test 3 — Get current user
        try:
            resp = await client.get("/auth/me", headers=auth_headers)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            ok = resp.json()["email"] == TEST_EMAIL_1
            _pass("Test 3 — Get current user", ok, "" if ok else "Email mismatch")
        except Exception as exc:
            _pass("Test 3 — Get current user", False, str(exc))

        # Test 4 — Credits balance
        try:
            resp = await client.get("/credits/balance", headers=auth_headers)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            ok = resp.json()["credits_remaining"] == 100
            _pass("Test 4 — Credits balance", ok, "" if ok else f"Balance={resp.json()}")
        except Exception as exc:
            _pass("Test 4 — Credits balance", False, str(exc))

        # Test 5 — Credits deduction
        try:
            for _ in range(2):
                resp = await client.post(
                    "/credits/deduct",
                    json={"user_id": str(user_id_1) if user_id_1 else ""},
                    headers=internal_headers,
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

            async with AsyncSessionLocal() as session:
                credit = await session.scalar(
                    select(Credit).where(Credit.user_id == user_id_1)
                )
                ok = credit is not None and credit.credits_remaining == 98
            _pass("Test 5 — Credits deduction", ok, "" if ok else "Expected 98 credits")
        except Exception as exc:
            _pass("Test 5 — Credits deduction", False, str(exc))

        # Test 6 — Plaid link token
        try:
            resp = await client.post("/plaid/link-token", headers=auth_headers)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            link_token = resp.json()["link_token"]
            ok = isinstance(link_token, str) and link_token.startswith("link-")
            _pass("Test 6 — Plaid link token", ok, "" if ok else f"Token={link_token[:20]}...")
        except Exception as exc:
            _pass("Test 6 — Plaid link token", False, str(exc))

        # Test 7 — Stripe subscription
        stripe_sub_id: str | None = None
        try:
            _ensure_stripe_gold_price()
            create_body: dict[str, Any] = {"plan_type": "gold"}
            if settings.stripe_secret_key.startswith("sk_test_"):
                pm = stripe.PaymentMethod.create(
                    type="card",
                    card={"token": "tok_visa"},
                )
                create_body["stripe_payment_method_id"] = pm.id

            resp = await client.post(
                "/subscriptions/create",
                headers=auth_headers,
                json=create_body,
            )
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

            data = resp.json()
            stripe_sub_id = data["subscription_id"]
            ok = data["status"] == "trialing" and stripe_sub_id

            async with AsyncSessionLocal() as session:
                user = await session.scalar(
                    select(User).where(User.id == user_id_1)
                )
                sub = await session.scalar(
                    select(Subscription).where(Subscription.user_id == user_id_1)
                )
                ok = ok and user.subscription_status == "trialing" and sub is not None

            _pass("Test 7 — Stripe subscription", ok, "" if ok else "Subscription not trialing")
        except stripe.StripeError as exc:
            _pass(
                "Test 7 — Stripe subscription",
                False,
                f"{exc.user_message or exc}",
            )
        except Exception as exc:
            _pass("Test 7 — Stripe subscription", False, str(exc))

        # Test 8 — Webhook simulation
        try:
            if not stripe_customer_id or not user_id_1:
                raise RuntimeError("No Stripe customer from registration (run Test 1 first)")

            async with AsyncSessionLocal() as session:
                sub = await session.scalar(
                    select(Subscription).where(Subscription.user_id == user_id_1)
                )
                if sub is None:
                    sub = Subscription(
                        user_id=user_id_1,
                        plan_type="gold",
                        status="trialing",
                        stripe_subscription_id=stripe_sub_id or "sub_test_phase7",
                    )
                    session.add(sub)
                else:
                    sub.plan_type = sub.plan_type or "gold"
                    sub.status = "trialing"
                user = await session.get(User, user_id_1)
                if user:
                    user.subscription_status = "trialing"
                await session.commit()

            event_payload: dict[str, Any] = {
                "id": "evt_test_phase7",
                "object": "event",
                "type": "invoice.payment_succeeded",
                "data": {
                    "object": {
                        "id": "in_test_phase7",
                        "object": "invoice",
                        "customer": stripe_customer_id,
                        "subscription": stripe_sub_id,
                        "status": "paid",
                    }
                },
            }
            body = json.dumps(event_payload)
            sig = _stripe_signature(body, settings.stripe_webhook_secret)
            resp = await client.post(
                "/webhooks/stripe",
                content=body,
                headers={
                    "stripe-signature": sig,
                    "content-type": "application/json",
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

            async with AsyncSessionLocal() as session:
                user = await session.scalar(
                    select(User).where(User.id == user_id_1)
                )
                credit = await session.scalar(
                    select(Credit).where(Credit.user_id == user_id_1)
                )
                ok = (
                    user.subscription_status == "active"
                    and credit is not None
                    and credit.credits_remaining >= 100
                )
            _pass("Test 8 — Webhook simulation", ok, "" if ok else "Status/credits not updated")
        except Exception as exc:
            _pass("Test 8 — Webhook simulation", False, str(exc))

        # Test 9 — Referral
        try:
            resp = await client.post("/auth/register", json=REGISTER_BODY_2)
            if resp.status_code != 200:
                raise RuntimeError(f"Register test2 failed: {resp.text}")
            token_2 = resp.json()["access_token"]
            user_id_2 = UUID(resp.json()["user_id"])

            resp = await client.post(
                "/subscriptions/apply-referral",
                headers={"Authorization": f"Bearer {token_2}"},
                json={"referral_code": referral_code_1},
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Apply referral failed: {resp.text}")

            async with AsyncSessionLocal() as session:
                referral = await session.scalar(
                    select(Referral).where(Referral.referred_id == user_id_2)
                )
                ok = referral is not None and resp.json().get("referral_created") is True
            _pass("Test 9 — Referral", ok, "" if ok else "Referral record missing")
        except Exception as exc:
            _pass("Test 9 — Referral", False, str(exc))

    # Test 10 — Cleanup
    try:
        await _cleanup_users([TEST_EMAIL_1, TEST_EMAIL_2])
        async with AsyncSessionLocal() as session:
            remaining = await session.scalar(
                select(User).where(User.email.in_([TEST_EMAIL_1, TEST_EMAIL_2]))
            )
        ok = remaining is None
        _pass("Test 10 — Cleanup", ok, "" if ok else "Test users still in database")
    except Exception as exc:
        _pass("Test 10 — Cleanup", False, str(exc))

    await engine.dispose()

    print("\n=== Summary ===")
    passed = sum(1 for v in TEST_RESULTS.values() if v)
    total = len(TEST_RESULTS)
    print(f"{passed}/{total} tests passed\n")

    for name, ok in TEST_RESULTS.items():
        if not ok:
            print(f"  FAIL: {name} — {TEST_ERRORS.get(name, 'unknown')}")

    if passed < total:
        sys.exit(1)


def main() -> None:
    asyncio.run(run_tests())


if __name__ == "__main__":
    main()
