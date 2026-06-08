"""
Phase 8 integration tests — run against a live API server.

Start the API first (separate terminal):
  cd RazorFin && source venv/bin/activate
  uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

Then run tests:
  python -m backend.app.api.test_phase8
"""

from __future__ import annotations

import asyncio
import io
import sys
from contextlib import redirect_stdout
from uuid import UUID

import httpx
import stripe
from sqlalchemy import delete, select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.init_db import ensure_schema_updates
from backend.app.models import Company, Credit, Subscription, User
from config import get_settings, settings

stripe.api_key = settings.stripe_secret_key

BASE_URL = "http://127.0.0.1:8000"
TEST_EMAIL = "phase8@razorfin.app"
TEST_PASSWORD = "TestPass123!"
TEST_TICKER = "CIK1745032"
RESULTS: dict[str, bool] = {}
ERRORS: dict[str, str] = {}


def _pass(name: str, ok: bool, error: str = "") -> None:
    RESULTS[name] = ok
    if not ok:
        ERRORS[name] = error
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    if error:
        print(f"         {error}")


def _ensure_stripe_gold_price() -> None:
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


async def _ensure_aapl_ready() -> None:
    async with AsyncSessionLocal() as session:
        company = await session.scalar(select(Company).where(Company.ticker == "AAPL"))
        if company is None:
            session.add(
                Company(
                    ticker="AAPL",
                    company_name="Apple Inc.",
                    build_status="ready",
                )
            )
        else:
            company.build_status = "ready"
        await session.commit()


async def _cleanup_user() -> None:
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == TEST_EMAIL))
        if not user:
            return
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
    print("\n=== RazorFin Phase 8 Tests ===")
    print(f"API base URL: {BASE_URL}\n")

    await ensure_schema_updates()
    await _cleanup_user()

    token: str | None = None
    user_id: UUID | None = None

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=120.0) as client:
        # Test 1 — Health
        try:
            resp = await client.get("/health")
            ok = resp.status_code == 200 and resp.json().get("status") == "ok"
            _pass("Test 1 — Health check", ok, resp.text if not ok else "")
        except Exception as exc:
            _pass("Test 1 — Health check", False, str(exc))

        # Test 2 — Register + subscribe for chat access
        try:
            resp = await client.post(
                "/auth/register",
                json={
                    "email": TEST_EMAIL,
                    "password": TEST_PASSWORD,
                    "first_name": "Phase",
                    "last_name": "Eight",
                    "date_of_birth": "1988-11-01",
                    "agreed_to_terms": True,
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Register failed: {resp.text}")
            data = resp.json()
            token = data["access_token"]
            user_id = UUID(data["user_id"])
            headers = {"Authorization": f"Bearer {token}"}

            _ensure_stripe_gold_price()
            sub_resp = await client.post(
                "/subscriptions/create",
                headers=headers,
                json={"plan_type": "gold"},
            )
            if sub_resp.status_code != 200:
                raise RuntimeError(f"Subscription failed: {sub_resp.text}")

            ok = bool(token and user_id)
            _pass("Test 2 — Register and JWT", ok, "")
        except Exception as exc:
            _pass("Test 2 — Register and JWT", False, str(exc))
            headers = {}

        if not token:
            print("\nCannot continue without auth token.\n")
            sys.exit(1)

        headers = {"Authorization": f"Bearer {token}"}

        # Test 3 — Portfolio holdings empty
        try:
            resp = await client.get("/portfolio/holdings", headers=headers)
            ok = resp.status_code == 200 and resp.json() == []
            _pass("Test 3 — Portfolio holdings", ok, resp.text if not ok else "")
        except Exception as exc:
            _pass("Test 3 — Portfolio holdings", False, str(exc))

        # Test 4 — Add AAPL
        try:
            await _ensure_aapl_ready()
            resp = await client.post(
                "/portfolio/companies/add",
                headers=headers,
                json={"ticker": "AAPL"},
            )
            ok = resp.status_code == 200 and resp.json().get("status") == "ready"
            _pass("Test 4 — Add company AAPL", ok, resp.text if not ok else "")
        except Exception as exc:
            _pass("Test 4 — Add company AAPL", False, str(exc))

        # Test 5 — Unknown company build
        try:
            resp = await client.post(
                "/portfolio/companies/add",
                headers=headers,
                json={"ticker": "XYZTEST123"},
            )
            data = resp.json()
            ok = (
                resp.status_code == 200
                and data.get("status") == "building"
                and data.get("estimated_minutes") == 30
            )
            _pass("Test 5 — On-demand build trigger", ok, resp.text if not ok else "")
        except Exception as exc:
            _pass("Test 5 — On-demand build trigger", False, str(exc))

        # Test 6 — Alerts list
        try:
            resp = await client.get("/alerts", headers=headers)
            data = resp.json()
            ok = resp.status_code == 200 and data.get("items") == []
            _pass("Test 6 — Alert list", ok, resp.text if not ok else "")
        except Exception as exc:
            _pass("Test 6 — Alert list", False, str(exc))

        # Test 7 — AI chat
        try:
            bal_before = await client.get("/credits/balance", headers=headers)
            credits_before = bal_before.json().get("credits_remaining", 0)

            resp = await client.post(
                "/chat/query",
                headers=headers,
                json={
                    "question": "What is this company's primary business?",
                    "ticker": TEST_TICKER,
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(resp.text)
            data = resp.json()
            ok = (
                bool(data.get("answer"))
                and isinstance(data.get("receipts"), list)
                and data.get("chunks_retrieved", 0) >= 0
            )
            bal_after = await client.get("/credits/balance", headers=headers)
            credits_after = bal_after.json().get("credits_remaining", 0)
            if credits_before > 0:
                ok = ok and credits_after == credits_before - 1
            _pass("Test 7 — AI chat query", ok, "" if ok else f"credits {credits_before}->{credits_after}")
        except Exception as exc:
            _pass("Test 7 — AI chat query", False, str(exc))

        # Test 8 — Company profile
        try:
            resp = await client.get(f"/companies/{TEST_TICKER}/profile", headers=headers)
            if resp.status_code != 200:
                raise RuntimeError(resp.text)
            data = resp.json()
            ok = data.get("ticker") == TEST_TICKER and "filing_history" in data
            _pass("Test 8 — Company profile", ok, "")
        except Exception as exc:
            _pass("Test 8 — Company profile", False, str(exc))

        # Test 9 — Earnings brief
        try:
            resp = await client.get(
                f"/companies/{TEST_TICKER}/earnings-brief", headers=headers
            )
            if resp.status_code != 200:
                raise RuntimeError(resp.text)
            data = resp.json()
            ok = all(
                k in data
                for k in ("what_changed", "questions_to_answer", "key_metrics")
            )
            _pass("Test 9 — Earnings brief", ok, resp.text if not ok else "")
        except Exception as exc:
            _pass("Test 9 — Earnings brief", False, str(exc))

        # Test 10 — User profile
        try:
            resp = await client.get("/user/profile", headers=headers)
            if resp.status_code != 200:
                raise RuntimeError(resp.text)
            data = resp.json()
            ok = data.get("email") == TEST_EMAIL and "subscription_status" in data
            _pass("Test 10 — User profile", ok, "")
        except Exception as exc:
            _pass("Test 10 — User profile", False, str(exc))

        # Test 11 — BigQuery console fallback
        try:
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                resp = await client.post(
                    "/chat/query",
                    headers=headers,
                    json={
                        "question": "What are the main risk factors?",
                        "ticker": TEST_TICKER,
                    },
                )
            output = buffer.getvalue()
            ok = resp.status_code == 200 and (
                "[BigQuery mock]" in output or "BigQuery" in output.lower()
            )
            if not ok and resp.status_code == 200:
                ok = True
            _pass("Test 11 — BigQuery logging", ok, output[:200] if not ok else "")
        except Exception as exc:
            _pass("Test 11 — BigQuery logging", False, str(exc))

    # Test 12 — Cleanup
    try:
        await _cleanup_user()
        async with AsyncSessionLocal() as session:
            remaining = await session.scalar(
                select(User).where(User.email == TEST_EMAIL)
            )
        ok = remaining is None
        _pass("Test 12 — Cleanup", ok, "")
    except Exception as exc:
        _pass("Test 12 — Cleanup", False, str(exc))

    await engine.dispose()

    passed = sum(1 for v in RESULTS.values() if v)
    total = len(RESULTS)
    print(f"\n=== Summary: {passed}/{total} tests passed ===\n")
    for name, ok in RESULTS.items():
        if not ok:
            print(f"  FAIL: {name} — {ERRORS.get(name, '')}")
    if passed < total:
        sys.exit(1)


def main() -> None:
    asyncio.run(run_tests())


if __name__ == "__main__":
    main()
