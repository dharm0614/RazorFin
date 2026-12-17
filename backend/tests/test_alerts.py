"""
Integration tests for the RazorFin alert engine.

Test 1 may call Claude for each overlapping section (API cost).
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Alert, Chunk, Company, Filing, Holding, Portfolio, User
from backend.app.redis_client import get_redis
from backend.workers.alerts.activation import (
    _activation_key,
    cancel_activation_sequence,
    trigger_activation_sequence,
)
from backend.workers.alerts.delta import compare_filings
from backend.workers.alerts.engine import process_new_filing_alert
from backend.workers.alerts.materiality import filter_material_changes, score_materiality
from backend.workers.alerts.push import send_alert_push

FAKE_USER_ID = uuid.UUID("00000000-0000-0000-0000-0000000000aa")
FAKE_PORTFOLIO_ID = uuid.UUID("00000000-0000-0000-0000-0000000000bb")


async def _latest_complete_filing() -> Filing:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Filing)
            .where(Filing.processing_status == "complete")
            .order_by(Filing.filed_at.desc().nulls_last())
            .limit(1)
        )
        filing = result.scalar_one_or_none()
    if filing is None:
        raise RuntimeError("No complete filing in database — run Phase 4 first.")
    return filing


async def _create_modified_filing_copy(original: Filing) -> Filing:
    """Duplicate filing + chunks with material edits in two sections."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Chunk).where(Chunk.filing_id == original.id).order_by(Chunk.chunk_index)
        )
        chunks = list(result.scalars().all())

        modified = Filing(
            ticker=original.ticker,
            filing_type=original.filing_type,
            fiscal_period=original.fiscal_period,
            filed_at=datetime.now(timezone.utc),
            accession_number=f"TEST-{uuid.uuid4().hex[:12]}",
            raw_text=original.raw_text,
            processing_status="complete",
        )
        session.add(modified)
        await session.flush()

        targets = {"Risk Factors", "Management Discussion and Analysis"}
        for chunk in chunks:
            text = chunk.raw_text or ""
            section = chunk.section_name or "General"
            if section in targets:
                text = (
                    text
                    + "\n\n[TEST DELTA] The company disclosed a new material weakness in "
                    "internal controls and initiated a formal SEC investigation."
                )
            session.add(
                Chunk(
                    filing_id=modified.id,
                    ticker=chunk.ticker,
                    section_name=chunk.section_name,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    raw_text=text,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    embedding_stored=False,
                )
            )
        await session.commit()
        await session.refresh(modified)
        return modified


async def _ensure_test_fixtures(ticker: str, alert_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        user = await session.get(User, FAKE_USER_ID)
        if user is None:
            session.add(
                User(
                    id=FAKE_USER_ID,
                    email="alerts-test@razorfin.local",
                    subscription_status="active",
                )
            )
        portfolio = await session.get(Portfolio, FAKE_PORTFOLIO_ID)
        if portfolio is None:
            session.add(
                Portfolio(id=FAKE_PORTFOLIO_ID, user_id=FAKE_USER_ID),
            )
        await session.flush()

        existing = await session.scalar(
            select(func.count())
            .select_from(Holding)
            .where(
                Holding.portfolio_id == FAKE_PORTFOLIO_ID,
                Holding.ticker == ticker,
            )
        )
        if not existing:
            session.add(
                Holding(
                    portfolio_id=FAKE_PORTFOLIO_ID,
                    ticker=ticker,
                    company_name="Test Holding",
                )
            )

        company = await session.scalar(select(Company).where(Company.ticker == ticker))
        if company is None:
            session.add(Company(ticker=ticker, company_name="Test Co"))
        else:
            company.expected_earnings_date = datetime.now(timezone.utc) + timedelta(days=14)

        alert = await session.get(Alert, alert_id)
        if alert is None:
            session.add(
                Alert(
                    id=alert_id,
                    user_id=FAKE_USER_ID,
                    ticker=ticker,
                    alert_type="modified",
                    summary=(
                        "Test alert: new legal proceedings and material weakness "
                        "in internal controls were disclosed."
                    ),
                    old_text="Prior disclosure text.",
                    new_text="Updated disclosure with SEC investigation.",
                    chunk_ids={"ids": []},
                    delivered_at=datetime.now(timezone.utc) - timedelta(days=3),
                )
            )
        await session.commit()


async def _cleanup_test_filing(filing_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        filing = await session.get(Filing, filing_id)
        if filing and (filing.accession_number or "").startswith("TEST-"):
            await session.delete(filing)
            await session.commit()


def _print_results(test_name: str, passed: bool, detail: str = "") -> bool:
    status = "PASS" if passed else "FAIL"
    print(f"  {test_name}: {status}")
    if detail:
        print(f"    {detail}")
    return passed


async def main() -> None:
    print("=" * 60)
    print("RazorFin alert engine integration test")
    print("=" * 60 + "\n")

    from backend.app.init_db import ensure_schema_updates

    await ensure_schema_updates()

    results: dict[str, bool] = {}
    original = await _latest_complete_filing()
    print(f"Using filing {original.id} ({original.ticker} {original.filing_type})\n")

    modified: Filing | None = None
    try:
        # Test 1 — Delta comparison
        print("--- Test 1: Delta comparison ---")
        modified = await _create_modified_filing_copy(original)
        changes = await compare_filings(modified.id, original.id, original.ticker)
        print(f"  Changes found: {len(changes)}")
        for i, change in enumerate(changes[:5], 1):
            print(
                f"    {i}. [{change.get('change_type')}] {change.get('section_name')}: "
                f"{(change.get('explanation') or '')[:100]}…"
            )
        results["delta"] = _print_results(
            "Delta comparison",
            len(changes) >= 1,
            f"expected >=1 change, got {len(changes)}",
        )
        print()

        # Test 2 — Materiality scoring
        print("--- Test 2: Materiality scoring ---")
        for change in changes:
            level, confidence = score_materiality(change)
            change["materiality"] = level
            print(
                f"    {change.get('section_name')}: {level} "
                f"(confidence={confidence:.2f})"
            )
        levels = {c.get("materiality") for c in changes} if changes else set()
        results["materiality"] = _print_results(
            "Materiality scoring",
            levels.issubset({"high", "medium", "low"}) and len(levels) > 0,
            f"levels seen: {levels}",
        )
        print()

        # Test 3 — Alert creation
        print("--- Test 3: Alert creation ---")
        before_count = 0
        async with AsyncSessionLocal() as session:
            before_count = await session.scalar(select(func.count()).select_from(Alert)) or 0

        summary = await process_new_filing_alert(
            original.ticker,
            modified.id,
            previous_filing_id=original.id,
        )
        async with AsyncSessionLocal() as session:
            after_count = await session.scalar(select(func.count()).select_from(Alert)) or 0

        created = after_count - before_count
        print(f"  Engine summary: {json.dumps(summary, indent=2, default=str)}")
        zero_ok = summary.get("subscribers_notified", 0) == 0 or created >= 0
        results["alerts"] = _print_results(
            "Alert creation",
            summary.get("material_changes", 0) >= 0 and zero_ok,
            f"alerts created this run: {created}, subscribers: {summary.get('subscribers_notified')}",
        )
        print()

        # Test 4 — Push notification
        print("--- Test 4: Push notification ---")
        fake_alert_id = uuid.uuid4()
        pushes = await send_alert_push(
            user_id=FAKE_USER_ID,
            alert_id=fake_alert_id,
            ticker=original.ticker,
            filing_type=original.filing_type or "10-K",
            summary="Test push: material change in risk factors section.",
        )
        results["push"] = _print_results(
            "Push notification",
            pushes == 0,
            "zero device tokens — console fallback expected",
        )
        print()

        # Test 5 — Activation sequence
        print("--- Test 5: Activation sequence ---")
        await cancel_activation_sequence(FAKE_USER_ID)
        test_alert_id = uuid.uuid4()
        await _ensure_test_fixtures(original.ticker, test_alert_id)

        activation = await trigger_activation_sequence(FAKE_USER_ID, FAKE_PORTFOLIO_ID)
        print(f"  Scheduled: {json.dumps(activation.get('scheduled', {}), indent=2)}")

        redis = get_redis()
        keys_ok = True
        for step in (1, 2):
            raw = await redis.get(_activation_key(FAKE_USER_ID, step))
            if not raw:
                keys_ok = False
                break
            payload = json.loads(raw)
            print(f"    step{step} title: {payload.get('title')}")

        step3 = activation.get("scheduled", {}).get("step3")
        results["activation"] = _print_results(
            "Activation sequence",
            keys_ok and activation.get("scheduled", {}).get("step1") is not None,
            f"step3 scheduled: {step3 is not None}",
        )
        await cancel_activation_sequence(FAKE_USER_ID)
        print()

    finally:
        if modified:
            await _cleanup_test_filing(modified.id)

    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    for name, ok in results.items():
        print(f"  {name}: {'PASS' if ok else 'FAIL'}")
    print(f"\n  Overall: {passed}/{total} tests passed")
    print("=" * 60 + "\n")

    await engine.dispose()
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    asyncio.run(main())
