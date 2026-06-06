"""Main alert engine — delta comparison, materiality, DB alerts, and push delivery."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Alert, Chunk, Company, Filing, Holding, Portfolio, Watchlist
from backend.services.analytics import schedule_log_alert_event
from backend.workers.alerts.delta import compare_filings
from backend.workers.alerts.materiality import filter_material_changes
from backend.workers.alerts.summaries import (
    generate_alert_explanation,
    generate_alert_summary,
)
from backend.services.push_notifications import send_push_notification

logger = logging.getLogger(__name__)


async def _previous_filing_id(
    ticker: str,
    filing_type: Optional[str],
    before_filing_id: UUID,
) -> Optional[UUID]:
    async with AsyncSessionLocal() as session:
        query = (
            select(Filing)
            .where(
                Filing.ticker == ticker,
                Filing.processing_status == "complete",
                Filing.id != before_filing_id,
            )
            .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
        )
        if filing_type:
            query = query.where(Filing.filing_type == filing_type)
        result = await session.execute(query.limit(1))
        prev = result.scalar_one_or_none()
    return prev.id if prev else None


async def _days_before_earnings(ticker: str) -> Optional[int]:
    async with AsyncSessionLocal() as session:
        company = await session.scalar(
            select(Company).where(Company.ticker == ticker.upper())
        )
    if not company or not company.expected_earnings_date:
        return None
    now = datetime.now(timezone.utc)
    earnings = company.expected_earnings_date
    if earnings.tzinfo is None:
        earnings = earnings.replace(tzinfo=timezone.utc)
    return max(0, (earnings - now).days)


async def _subscriber_user_ids(ticker: str) -> list[UUID]:
    async with AsyncSessionLocal() as session:
        portfolio_result = await session.execute(
            select(Portfolio.user_id)
            .join(Holding, Holding.portfolio_id == Portfolio.id)
            .where(func.upper(Holding.ticker) == ticker.upper())
            .distinct()
        )
        watchlist_result = await session.execute(
            select(Watchlist.user_id)
            .where(func.upper(Watchlist.ticker) == ticker.upper())
            .distinct()
        )
        ids = {row[0] for row in portfolio_result.all()} | {
            row[0] for row in watchlist_result.all()
        }
        return list(ids)


async def _chunk_ids_for_section(
    filing_id: UUID,
    section_name: str,
    limit: int = 5,
) -> list[str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Chunk.id)
            .where(
                Chunk.filing_id == filing_id,
                Chunk.section_name == section_name,
            )
            .order_by(Chunk.chunk_index)
            .limit(limit)
        )
        return [str(row[0]) for row in result.all()]


async def process_new_filing_alert(
    ticker: str,
    new_filing_id: UUID,
    previous_filing_id: Optional[UUID] = None,
) -> dict[str, Any]:
    """
    Run forensic delta comparison and notify subscribers of material changes.
    """
    summary: dict[str, Any] = {
        "ticker": ticker,
        "new_filing_id": str(new_filing_id),
        "changes_identified": 0,
        "material_changes": 0,
        "alerts_created": 0,
        "subscribers_notified": 0,
        "skipped": False,
    }

    async with AsyncSessionLocal() as session:
        new_filing = await session.get(Filing, new_filing_id)
    if new_filing is None:
        raise ValueError(f"Filing {new_filing_id} not found")

    filing_type = new_filing.filing_type or "10-K"
    prev_id = previous_filing_id or await _previous_filing_id(
        ticker, new_filing.filing_type, new_filing_id
    )

    if prev_id is None:
        logger.info(
            "First filing for %s (%s) — skipping delta comparison",
            ticker,
            filing_type,
        )
        summary["skipped"] = True
        summary["reason"] = "first_filing"
        return summary

    changes = await compare_filings(new_filing_id, prev_id, ticker)
    summary["changes_identified"] = len(changes)

    material_changes = filter_material_changes(changes)
    summary["material_changes"] = len(material_changes)

    if not material_changes:
        logger.info(
            "No material changes detected for %s filing %s",
            ticker,
            new_filing_id,
        )
        return summary

    user_ids = await _subscriber_user_ids(ticker)
    days_before = await _days_before_earnings(ticker)
    if not user_ids:
        logger.info(
            "Material changes found for %s but no subscribers hold this ticker",
            ticker,
        )

    alerts_created = 0
    pushes_sent = 0

    for change in material_changes:
        section_name = change.get("section_name") or "General"
        change_description = (
            change.get("explanation")
            or f"{change.get('change_type', 'modified')} in {section_name}"
        )
        chunk_ids = await _chunk_ids_for_section(new_filing_id, section_name)
        if change.get("change_type") == "modified" and prev_id:
            old_ids = await _chunk_ids_for_section(prev_id, section_name)
            chunk_ids = list(dict.fromkeys(chunk_ids + old_ids))

        push_summary = await generate_alert_summary(
            ticker, change_description, filing_type
        )
        detail_explanation = await generate_alert_explanation(
            ticker=ticker,
            filing_type=filing_type,
            section_name=section_name,
            change_type=change.get("change_type") or "modified",
            old_text=change.get("old_text") or "",
            new_text=change.get("new_text") or "",
            change_description=change_description,
        )

        for user_id in user_ids:
            async with AsyncSessionLocal() as session:
                alert = Alert(
                    user_id=user_id,
                    ticker=ticker,
                    filing_id=new_filing_id,
                    alert_type=change.get("change_type"),
                    summary=detail_explanation,
                    change_summary=push_summary,
                    old_text=change.get("old_text"),
                    new_text=change.get("new_text"),
                    chunk_ids={"ids": chunk_ids, "section_name": section_name},
                    delivered_at=datetime.now(timezone.utc),
                    read_status="unread",
                    material_changes_detected=True,
                )
                session.add(alert)
                await session.flush()
                alert_id = alert.id
                await session.commit()

            alerts_created += 1
            push_result = await send_push_notification(
                user_id=user_id,
                title=f"{ticker} — {filing_type} Change",
                body=push_summary,
                data={
                    "type": "filing_alert",
                    "ticker": ticker,
                    "alert_id": str(alert_id),
                    "filing_type": filing_type,
                },
            )
            pushes_sent += push_result.get("sent", 0)

            schedule_log_alert_event(
                user_id=str(user_id),
                ticker=ticker,
                filing_type=filing_type,
                days_before_earnings=days_before,
                material_changes_detected=True,
                alert_id=str(alert_id),
            )

    summary["alerts_created"] = alerts_created
    summary["subscribers_notified"] = len(user_ids)
    summary["push_attempts"] = pushes_sent

    logger.info(
        "Alert engine %s — %s changes, %s material, %s alerts, %s subscribers",
        ticker,
        summary["changes_identified"],
        summary["material_changes"],
        alerts_created,
        len(user_ids),
    )
    return summary
