"""BigQuery behavioral event logging with console fallback for local dev."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

logger = logging.getLogger(__name__)

PROJECT_ID = "razorfin"
DATASET = "events"
QUERIES_TABLE = f"{PROJECT_ID}.{DATASET}.queries"
ALERT_INTERACTIONS_TABLE = f"{PROJECT_ID}.{DATASET}.alert_interactions"
RECEIPT_VIEWS_TABLE = f"{PROJECT_ID}.{DATASET}.receipt_views"

_bq_client: Any = None
_use_mock = False


def _credentials_path() -> Optional[Path]:
    raw = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_file() else None


def _init_client() -> Any:
    global _bq_client, _use_mock

    if _bq_client is not None or _use_mock:
        return _bq_client

    creds_path = _credentials_path()
    if not creds_path:
        logger.warning(
            "GOOGLE_APPLICATION_CREDENTIALS not set or file missing — "
            "BigQuery events will log to console"
        )
        _use_mock = True
        return None

    try:
        from google.cloud import bigquery

        _bq_client = bigquery.Client(project=PROJECT_ID)
        logger.info("BigQuery client initialized with %s", creds_path)
        return _bq_client
    except Exception as exc:
        logger.warning("BigQuery unavailable (%s) — using console fallback", exc)
        _use_mock = True
        return None


def _console_log(table: str, row: dict[str, Any]) -> None:
    print(f"[BigQuery mock] {table}: {json.dumps(row, default=str)}")


async def _insert_row(table: str, row: dict[str, Any]) -> None:
    client = _init_client()
    if client is None:
        _console_log(table, row)
        return

    def _sync_insert() -> None:
        errors = client.insert_rows_json(table, [row])
        if errors:
            logger.error("BigQuery insert errors for %s: %s", table, errors)

    await asyncio.to_thread(_sync_insert)


async def _log_query_event_impl(
    user_id: UUID,
    ticker: str,
    question: str,
    timestamp: datetime,
    days_before_earnings: Optional[int],
    session_id: UUID,
    market: str,
) -> None:
    row = {
        "user_id": str(user_id),
        "ticker": ticker.upper(),
        "question": question,
        "timestamp": timestamp.isoformat(),
        "days_before_earnings": days_before_earnings,
        "session_id": str(session_id),
        "market": market,
    }
    try:
        await _insert_row(QUERIES_TABLE, row)
    except Exception as exc:
        logger.error("log_query_event failed: %s", exc)
        _console_log(QUERIES_TABLE, row)


async def _log_alert_interaction_impl(
    user_id: UUID,
    alert_id: UUID,
    action: str,
    timestamp: datetime,
    ticker: Optional[str],
    days_before_earnings: Optional[int],
) -> None:
    row = {
        "user_id": str(user_id),
        "alert_id": str(alert_id),
        "action": action,
        "timestamp": timestamp.isoformat(),
        "ticker": ticker,
        "days_before_earnings": days_before_earnings,
    }
    try:
        await _insert_row(ALERT_INTERACTIONS_TABLE, row)
    except Exception as exc:
        logger.error("log_alert_interaction failed: %s", exc)
        _console_log(ALERT_INTERACTIONS_TABLE, row)


async def _log_receipt_view_impl(
    user_id: UUID,
    chunk_id: UUID,
    ticker: str,
    section_name: Optional[str],
    timestamp: datetime,
) -> None:
    row = {
        "user_id": str(user_id),
        "chunk_id": str(chunk_id),
        "ticker": ticker.upper(),
        "section_name": section_name,
        "timestamp": timestamp.isoformat(),
    }
    try:
        await _insert_row(RECEIPT_VIEWS_TABLE, row)
    except Exception as exc:
        logger.error("log_receipt_view failed: %s", exc)
        _console_log(RECEIPT_VIEWS_TABLE, row)


def log_query_event(
    user_id: UUID,
    ticker: str,
    question: str,
    timestamp: datetime,
    days_before_earnings: Optional[int],
    session_id: UUID,
    market: str = "US",
) -> None:
    """Fire-and-forget query analytics event."""
    asyncio.create_task(
        _log_query_event_impl(
            user_id,
            ticker,
            question,
            timestamp,
            days_before_earnings,
            session_id,
            market,
        )
    )


def log_alert_interaction(
    user_id: UUID,
    alert_id: UUID,
    action: str,
    timestamp: datetime,
    ticker: Optional[str],
    days_before_earnings: Optional[int],
) -> None:
    """Fire-and-forget alert interaction event."""
    asyncio.create_task(
        _log_alert_interaction_impl(
            user_id, alert_id, action, timestamp, ticker, days_before_earnings
        )
    )


def log_receipt_view(
    user_id: UUID,
    chunk_id: UUID,
    ticker: str,
    section_name: Optional[str],
    timestamp: datetime,
) -> None:
    """Fire-and-forget receipt view event."""
    asyncio.create_task(
        _log_receipt_view_impl(user_id, chunk_id, ticker, section_name, timestamp)
    )
