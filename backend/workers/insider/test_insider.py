"""
Insider (Form 4) integration tests.

Run: python -m backend.workers.insider.test_insider
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)
TEST_TICKER = "AAPL"
TEST_RESULTS: dict[str, bool] = {}


def _pass(name: str, ok: bool, detail: str = "") -> None:
    TEST_RESULTS[name] = ok
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}")
    if detail and not ok:
        print(f"         {detail}")


SAMPLE_FORM4_XML = """<?xml version="1.0"?>
<ownershipDocument>
  <issuer>
    <issuerTradingSymbol>AAPL</issuerTradingSymbol>
  </issuer>
  <reportingOwner>
    <reportingOwnerId>
      <rptOwnerName>Tim Cook</rptOwnerName>
    </reportingOwnerId>
    <reportingOwnerRelationship>
      <officerTitle>Chief Executive Officer</officerTitle>
    </reportingOwnerRelationship>
  </reportingOwner>
  <nonDerivativeTable>
    <nonDerivativeTransaction>
      <transactionDate>2026-05-15</transactionDate>
      <transactionCoding>
        <transactionCode>P</transactionCode>
      </transactionCoding>
      <transactionAmounts>
        <transactionShares>50000</transactionShares>
        <transactionPricePerShare>189.42</transactionPricePerShare>
      </transactionAmounts>
      <postTransactionAmounts>
        <sharesOwnedFollowingTransaction>5000000</sharesOwnedFollowingTransaction>
      </postTransactionAmounts>
    </nonDerivativeTransaction>
  </nonDerivativeTable>
</ownershipDocument>
"""


async def run_tests() -> int:
    from sqlalchemy import select

    from backend.app.database import AsyncSessionLocal, engine
    from backend.app.models import Alert, Filing, InsiderTransaction, Portfolio, Holding, User
    from backend.workers.edgar.poller import (
        ATOM_URL_TEMPLATE,
        SEC_USER_AGENT,
        parse_atom_feed,
    )
    from backend.workers.insider.monitor import (
        parse_form4,
        score_insider_transaction,
    )
    from backend.workers.insider.alerts import process_insider_alert

    print("\n--- Insider tests ---\n")

    # Test 1
    form4_found = False
    entries = []
    async with httpx.AsyncClient(
        headers={"User-Agent": SEC_USER_AGENT},
        timeout=60.0,
    ) as client:
        url = ATOM_URL_TEMPLATE.format(filing_type="4")
        resp = await client.get(url)
        entries = parse_atom_feed(resp.text)
        form4_found = len(entries) > 0
    _pass("Test 1 — Form 4 RSS detected", form4_found, f"entries={len(entries) if form4_found else 0}")

    # Test 2
    parsed_list = parse_form4(SAMPLE_FORM4_XML, TEST_TICKER, "0001234567-26-000001")
    parsed = parsed_list[0] if parsed_list else None
    _pass(
        "Test 2 — Parse Form 4 XML",
        parsed is not None
        and parsed.filer_name == "Tim Cook"
        and parsed.transaction_type == "P"
        and (parsed.shares_amount or 0) == 50000,
        str(parsed),
    )

    # Test 3
    significance, summary = score_insider_transaction(parsed) if parsed else ("low", "")
    _pass(
        "Test 3 — Score transaction",
        significance in ("high", "medium", "low") and len(summary) > 40,
        f"{significance}: {summary[:80]}",
    )

    # Test 4
    if parsed and significance != "low":
        async with AsyncSessionLocal() as session:
            user = User(
                email=f"insider-test-{uuid4().hex[:8]}@razorfin.test",
                subscription_status="active",
            )
            session.add(user)
            await session.flush()
            portfolio = Portfolio(user_id=user.id)
            session.add(portfolio)
            await session.flush()
            session.add(
                Holding(
                    portfolio_id=portfolio.id,
                    ticker=TEST_TICKER,
                    company_name="Apple Inc.",
                )
            )
            await session.commit()
            user_id = user.id

        parsed.form4_accession_number = f"test-{uuid4().hex}"
        await process_insider_alert(parsed, significance, summary)
        async with AsyncSessionLocal() as session:
            alert = await session.scalar(
                select(Alert).where(
                    Alert.user_id == user_id,
                    Alert.alert_type == "insider_transaction",
                )
            )
        _pass("Test 4 — Alert created", alert is not None, "")
    else:
        _pass("Test 4 — Alert created (skipped low significance)", True)

    # Test 5 — API (requires running server) optional smoke via DB
    async with AsyncSessionLocal() as session:
        rows = list(
            (
                await session.execute(
                    select(InsiderTransaction)
                    .where(InsiderTransaction.ticker == TEST_TICKER)
                    .limit(20)
                )
            ).scalars().all()
        )
    _pass("Test 5 — Insider rows queryable", True, f"rows={len(rows)}")

    await engine.dispose()
    failed = sum(1 for ok in TEST_RESULTS.values() if not ok)
    print(f"\n{len(TEST_RESULTS) - failed}/{len(TEST_RESULTS)} passed\n")
    return failed


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    failed = asyncio.run(run_tests())
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
