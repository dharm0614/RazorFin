"""
Insider transaction alerts: PostgreSQL, push notifications, BigQuery.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.bigquery_client import log_alert_interaction
from backend.app.database import AsyncSessionLocal
from backend.app.models import Alert, Holding, InsiderTransaction, Portfolio, Watchlist
from backend.services.push_notifications import send_push_notification
from backend.app.models import Chunk
from backend.app.pinecone_client import ensure_embedding_index, get_index
from backend.workers.insider.monitor import Form4Transaction
from backend.workers.processing.filing_processor import (
    _embed_batch_with_retry,
)

logger = logging.getLogger(__name__)


async def _index_insider_for_rag(
    parsed: Form4Transaction,
    summary: str,
    significance: str,
) -> None:
    """Embed insider summary as a searchable Pinecone chunk."""
    import os

    voyage_key = os.getenv("VOYAGE_API_KEY", "").strip()
    if not voyage_key:
        return

    text = (
        f"Insider transaction ({significance} significance). "
        f"{summary}"
    )
    async with AsyncSessionLocal() as session:
        chunk = Chunk(
            filing_id=None,
            transcript_id=None,
            source_type="insider",
            ticker=parsed.ticker,
            section_name="Form 4",
            speaker_name=parsed.filer_name,
            speaker_title=parsed.filer_title,
            page_number=1,
            chunk_index=0,
            raw_text=text,
            char_start=0,
            char_end=len(text),
            embedding_stored=False,
        )
        session.add(chunk)
        await session.flush()
        chunk_id = chunk.id
        await session.commit()

    try:
        embeddings = await _embed_batch_with_retry([text], voyage_key)
        ensure_embedding_index()
        index = get_index()
        index.upsert(
            vectors=[
                (
                    str(chunk_id),
                    embeddings[0],
                    {
                        "ticker": parsed.ticker,
                        "source_type": "insider",
                        "section_name": "Form 4",
                        "speaker_name": parsed.filer_name or "",
                        "chunk_index": 0,
                        "char_start": 0,
                        "char_end": len(text),
                        "chunk_id": str(chunk_id),
                    },
                )
            ]
        )
        async with AsyncSessionLocal() as session:
            from sqlalchemy import update

            await session.execute(
                update(Chunk).where(Chunk.id == chunk_id).values(embedding_stored=True)
            )
            await session.commit()
    except Exception as exc:
        logger.error("Insider Pinecone index failed: %s", exc)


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


def _push_body(tx: Form4Transaction) -> str:
    role = tx.filer_title or "Insider"
    name = tx.filer_name or "Reporting owner"
    verb = "bought" if tx.transaction_type == "P" else "sold"
    shares = tx.shares_amount or 0
    price = tx.price_per_share or 0
    return f"{role} {name} {verb} {shares:,.0f} shares at ${price:,.2f}"


async def process_insider_alert(
    parsed: Form4Transaction,
    significance: str,
    summary: str,
) -> dict[str, Any]:
    """
    Persist insider transaction, create alerts for subscribers, push, log BigQuery.
    Only high/medium significance should be passed in.
    """
    result: dict[str, Any] = {
        "ticker": parsed.ticker,
        "significance": significance,
        "alerts_created": 0,
        "pushes_sent": 0,
    }

    async with AsyncSessionLocal() as session:
        stmt = (
            insert(InsiderTransaction)
            .values(
                ticker=parsed.ticker,
                filer_name=parsed.filer_name,
                filer_title=parsed.filer_title,
                transaction_type=parsed.transaction_type,
                shares_amount=parsed.shares_amount,
                price_per_share=parsed.price_per_share,
                total_value=parsed.total_value,
                transaction_date=parsed.transaction_date,
                ownership_type=parsed.ownership_type,
                post_transaction_shares=parsed.post_transaction_shares,
                significance=significance,
                summary=summary,
                form4_accession_number=parsed.form4_accession_number,
            )
            .on_conflict_do_nothing(index_elements=[InsiderTransaction.form4_accession_number])
            .returning(InsiderTransaction.id)
        )
        insert_result = await session.execute(stmt)
        row = insert_result.first()
        if row:
            insider_id = row[0]
        else:
            existing = await session.scalar(
                select(InsiderTransaction).where(
                    InsiderTransaction.form4_accession_number
                    == parsed.form4_accession_number
                )
            )
            insider_id = existing.id if existing else None
        await session.commit()

    await _index_insider_for_rag(parsed, summary, significance)

    user_ids = await _subscriber_user_ids(parsed.ticker)
    if not user_ids:
        logger.info("No subscribers hold %s for insider alert", parsed.ticker)
        return result

    title = f"{parsed.ticker} — Insider Transaction"
    body = "Executive activity detected. Tap to view."
    now = datetime.now(timezone.utc)
    raw_old = parsed.raw_xml[:20000] if parsed.raw_xml else ""
    raw_new = json.dumps(
        {
            "filer_name": parsed.filer_name,
            "filer_title": parsed.filer_title,
            "transaction_type": parsed.transaction_type,
            "shares_amount": parsed.shares_amount,
            "price_per_share": parsed.price_per_share,
            "total_value": parsed.total_value,
            "transaction_date": parsed.transaction_date.isoformat()
            if parsed.transaction_date
            else None,
            "significance": significance,
        },
        default=str,
    )

    for user_id in user_ids:
        async with AsyncSessionLocal() as session:
            alert = Alert(
                user_id=user_id,
                ticker=parsed.ticker,
                filing_id=None,
                alert_type="insider_transaction",
                summary=summary,
                old_text=raw_old,
                new_text=raw_new,
                delivered_at=now,
                read_status="unread",
                material_changes_detected=True,
            )
            session.add(alert)
            await session.flush()
            alert_id = alert.id
            await session.commit()
            result["alerts_created"] += 1

        push_result = await send_push_notification(
            user_id=user_id,
            title=title,
            body=body,
            data={
                "alert_id": str(alert_id),
                "ticker": parsed.ticker,
                "type": "insider_alert",
            },
        )
        result["pushes_sent"] += push_result.get("sent", 0)

        log_alert_interaction(
            user_id=user_id,
            alert_id=alert_id,
            action="insider_delivered",
            timestamp=now,
            ticker=parsed.ticker,
            days_before_earnings=None,
        )

    return result
