"""
SEC Form 4 parsing, scoring, and filing-processor routing.
"""

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import func, select, update

from backend.app.database import AsyncSessionLocal
from backend.app.models import Filing, InsiderTransaction

logger = logging.getLogger(__name__)

_NS_PREFIXES = ("", "http://www.sec.gov/edgar/document/thirteenf/informationtable")


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _find_text(root: ET.Element, names: tuple[str, ...]) -> Optional[str]:
    for el in root.iter():
        if _local(el.tag) in names and el.text and el.text.strip():
            return el.text.strip()
    return None


def _parse_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        cleaned = re.sub(r"[^\d.\-]", "", value)
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    value = value.strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


@dataclass
class Form4Transaction:
    ticker: str
    filer_name: str
    filer_title: str
    transaction_date: Optional[datetime]
    transaction_type: str
    shares_amount: Optional[float]
    price_per_share: Optional[float]
    total_value: Optional[float]
    ownership_type: str
    post_transaction_shares: Optional[float]
    form4_accession_number: str
    is_10b5_1: bool = False
    raw_xml: str = ""


def parse_form4(xml_text: str, ticker: str, accession_number: str) -> list[Form4Transaction]:
    """Parse Form 4 XML into one or more non-derivative transactions."""
    transactions: list[Form4Transaction] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.error("Form 4 XML parse error %s: %s", accession_number, exc)
        return transactions

    issuer_ticker = (
        _find_text(root, ("issuerTradingSymbol", "issuerTradingSymbol"))
        or ticker
    ).upper()

    owner_name = _find_text(
        root,
        (
            "rptOwnerName",
            "reportingOwnerName",
        ),
    ) or "Unknown Insider"

    relationship = _find_text(
        root,
        (
            "officerTitle",
            "reportingOwnerRelationship",
            "isDirector",
            "isOfficer",
        ),
    ) or ""

    is_10b5_1 = bool(
        re.search(r"10b5-1|10b5\s*\(\s*1\s*\)", xml_text, re.IGNORECASE)
    )

    non_derivative_blocks: list[ET.Element] = []
    for el in root.iter():
        if _local(el.tag) in ("nonDerivativeTransaction", "nonDerivativeTable"):
            if _local(el.tag) == "nonDerivativeTransaction":
                non_derivative_blocks.append(el)
            else:
                non_derivative_blocks.extend(
                    child
                    for child in el
                    if _local(child.tag) == "nonDerivativeTransaction"
                )

    if not non_derivative_blocks:
        non_derivative_blocks = [
            el for el in root.iter() if _local(el.tag) == "nonDerivativeTransaction"
        ]

    for block in non_derivative_blocks:
        code = _find_text(
            block,
            ("transactionAcquiredDisposedCode", "transactionCode"),
        )
        tx_type = "P" if code and code.upper() in ("A", "P") else "S"
        if code and code.upper() in ("S", "D"):
            tx_type = "S"

        shares = _parse_float(
            _find_text(block, ("transactionShares", "transactionSharesValue"))
        )
        price = _parse_float(
            _find_text(block, ("transactionPricePerShare", "transactionPricePerShareValue"))
        )
        total = _parse_float(
            _find_text(block, ("transactionValue", "value"))
        )
        if total is None and shares is not None and price is not None:
            total = shares * price

        tx_date = _parse_date(
            _find_text(block, ("transactionDate",))
        ) or _parse_date(_find_text(root, ("periodOfReport",)))

        post_shares = _parse_float(
            _find_text(block, ("sharesOwnedFollowingTransaction",))
        )
        ownership = _find_text(block, ("directOrIndirectOwnership",)) or "D"

        transactions.append(
            Form4Transaction(
                ticker=issuer_ticker,
                filer_name=owner_name,
                filer_title=relationship,
                transaction_date=tx_date,
                transaction_type=tx_type,
                shares_amount=shares,
                price_per_share=price,
                total_value=total,
                ownership_type=ownership,
                post_transaction_shares=post_shares,
                form4_accession_number=accession_number,
                is_10b5_1=is_10b5_1,
                raw_xml=xml_text[:50000],
            )
        )

    if not transactions:
        transactions.append(
            Form4Transaction(
                ticker=issuer_ticker,
                filer_name=owner_name,
                filer_title=relationship,
                transaction_date=_parse_date(_find_text(root, ("periodOfReport",))),
                transaction_type="S",
                shares_amount=None,
                price_per_share=None,
                total_value=None,
                ownership_type="D",
                post_transaction_shares=None,
                form4_accession_number=accession_number,
                is_10b5_1=is_10b5_1,
                raw_xml=xml_text[:50000],
            )
        )

    return transactions


def _title_matches(title: str, keywords: tuple[str, ...]) -> bool:
    lower = title.lower()
    return any(k in lower for k in keywords)


async def _cluster_buy_count(ticker: str, as_of: datetime) -> int:
    window_start = as_of - timedelta(days=7)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(func.count())
            .select_from(InsiderTransaction)
            .where(
                InsiderTransaction.ticker == ticker,
                InsiderTransaction.transaction_type == "P",
                InsiderTransaction.transaction_date >= window_start,
                InsiderTransaction.transaction_date <= as_of,
            )
        )
        return int(result.scalar_one())


async def _months_since_last_purchase(
    ticker: str, filer_name: str, as_of: datetime
) -> Optional[int]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(InsiderTransaction.transaction_date)
            .where(
                InsiderTransaction.ticker == ticker,
                InsiderTransaction.filer_name == filer_name,
                InsiderTransaction.transaction_type == "P",
                InsiderTransaction.transaction_date < as_of,
            )
            .order_by(InsiderTransaction.transaction_date.desc())
            .limit(1)
        )
        prior = result.scalar_one_or_none()
    if not prior:
        return None
    delta = as_of - prior
    return int(delta.days / 30)


def score_insider_transaction(
    tx: Form4Transaction,
    cluster_buy_count: int = 0,
    months_since_prior_buy: Optional[int] = None,
) -> tuple[str, str]:
    """
    Return (significance, plain_english_summary).
    """
    title = tx.filer_title or ""
    total = tx.total_value or 0.0
    shares = tx.shares_amount or 0.0
    price = tx.price_per_share or 0.0
    action = "purchased" if tx.transaction_type == "P" else "sold"
    date_str = (
        tx.transaction_date.strftime("%B %d %Y")
        if tx.transaction_date
        else "an undisclosed date"
    )

    significance = "low"

    if tx.is_10b5_1 and tx.transaction_type == "S":
        significance = "low"
    elif total < 50_000 and tx.transaction_type == "P":
        significance = "low"
    elif "option" in title.lower() and tx.transaction_type == "P" and total < 50_000:
        significance = "low"
    elif tx.transaction_type == "P":
        if cluster_buy_count >= 3:
            significance = "high"
        elif _title_matches(title, ("chief executive", "ceo")) and total >= 500_000:
            significance = "high"
        elif _title_matches(title, ("chief financial", "cfo")) and total >= 500_000:
            significance = "high"
        elif total >= 1_000_000:
            significance = "high"
        elif _title_matches(title, ("director", "vice president", "vp")) and (
            100_000 <= total < 500_000
        ):
            significance = "medium"
        elif months_since_prior_buy is not None and months_since_prior_buy >= 12:
            significance = "medium"
        elif total >= 50_000:
            significance = "medium"
    elif tx.transaction_type == "S":
        if _title_matches(title, ("chief executive", "ceo", "chief financial", "cfo")):
            if tx.post_transaction_shares and shares > 0:
                pct = shares / (tx.post_transaction_shares + shares)
                if pct < 0.10 and not tx.is_10b5_1:
                    significance = "medium"

    company = tx.ticker
    summary = (
        f"{company} insider {tx.filer_name} ({title or 'Reporting Owner'}) {action} "
        f"{shares:,.0f} shares at ${price:,.2f} for a total of ${total:,.0f} on {date_str}."
    )

    if significance == "high" and tx.transaction_type == "P":
        if cluster_buy_count >= 3:
            summary += (
                f" This is part of a cluster of {cluster_buy_count} insider purchases "
                f"at {company} within the past week."
            )
        else:
            summary += (
                " CEO and CFO purchases of this size typically signal strong management "
                "confidence in upcoming results."
            )
    elif significance == "medium" and tx.transaction_type == "S" and tx.is_10b5_1:
        summary += (
            " The sale is associated with a pre-scheduled 10b5-1 plan."
        )
    elif significance == "medium" and months_since_prior_buy and months_since_prior_buy >= 12:
        summary += (
            f" This is the insider's first open-market purchase at {company} "
            f"in over {months_since_prior_buy} months."
        )
    elif significance == "low" and tx.is_10b5_1:
        summary += " The sale is associated with a pre-scheduled 10b5-1 plan."

    return significance, summary


async def handle_form4_filing(filing_id: UUID, ticker: str) -> dict[str, Any]:
    """Route Form 4 from filing processor through parse → score → alert."""
    from backend.workers.insider.alerts import process_insider_alert

    summary: dict[str, Any] = {"filing_id": str(filing_id), "processed": 0, "skipped": 0}

    async with AsyncSessionLocal() as session:
        filing = await session.scalar(select(Filing).where(Filing.id == filing_id))
        if not filing or not filing.raw_text:
            summary["error"] = "Missing filing text"
            return summary
        accession = filing.accession_number or str(filing_id)

    parsed_list = parse_form4(filing.raw_text, ticker, accession)
    for parsed in parsed_list:
        as_of = parsed.transaction_date or datetime.now(timezone.utc)
        cluster = await _cluster_buy_count(parsed.ticker, as_of)
        months = await _months_since_last_purchase(
            parsed.ticker, parsed.filer_name, as_of
        )
        significance, text_summary = score_insider_transaction(
            parsed, cluster_buy_count=cluster, months_since_prior_buy=months
        )

        if significance == "low":
            summary["skipped"] += 1
            continue

        await process_insider_alert(parsed, significance, text_summary)
        summary["processed"] += 1

    async with AsyncSessionLocal() as session:
        await session.execute(
            update(Filing)
            .where(Filing.id == filing_id)
            .values(processing_status="complete")
        )
        await session.commit()

    return summary
