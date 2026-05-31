"""BigQuery behavioral event logging for subscriber analytics."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from config import settings

logger = logging.getLogger(__name__)

_bq_client = None
_tables_ready = False
_init_lock = threading.Lock()


def _credentials_path() -> Optional[str]:
    raw = (
        settings.bigquery_credentials
        or settings.google_application_credentials
        or os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    ).strip()
    if not raw:
        return None
    from pathlib import Path

    path = Path(raw)
    return str(path) if path.is_file() else None


def _get_client():
    global _bq_client

    if _bq_client is not None:
        return _bq_client

    creds_path = _credentials_path()
    if not creds_path:
        logger.warning(
            "BigQuery credentials not configured — analytics events log to console"
        )
        return None

    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", creds_path)

    try:
        from google.cloud import bigquery

        _bq_client = bigquery.Client(project=settings.bigquery_project_id)
        return _bq_client
    except Exception as exc:
        logger.warning("BigQuery unavailable (%s) — using console fallback", exc)
        return None


def _ensure_tables() -> None:
    global _tables_ready

    with _init_lock:
        if _tables_ready:
            return

        client = _get_client()
        if client is None:
            _tables_ready = True
            return

        from google.cloud import bigquery

        project = settings.bigquery_project_id
        dataset_id = settings.bigquery_dataset
        dataset_ref = bigquery.Dataset(f"{project}.{dataset_id}")
        dataset_ref.location = "US"

        try:
            client.create_dataset(dataset_ref, exists_ok=True)
        except Exception as exc:
            logger.warning("Could not create BigQuery dataset: %s", exc)

        query_events_schema = [
            bigquery.SchemaField("event_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("user_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("ticker", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("query_text", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("query_timestamp", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("days_before_earnings", "INT64", mode="NULLABLE"),
            bigquery.SchemaField("filing_type", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("source_type", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("response_time_ms", "INT64", mode="REQUIRED"),
        ]

        filing_alerts_schema = [
            bigquery.SchemaField("alert_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("user_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("ticker", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("filing_type", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("alert_timestamp", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("days_before_earnings", "INT64", mode="NULLABLE"),
            bigquery.SchemaField("material_changes_detected", "BOOL", mode="REQUIRED"),
        ]

        for table_id, schema in (
            ("query_events", query_events_schema),
            ("filing_alerts", filing_alerts_schema),
        ):
            table_ref = bigquery.Table(f"{project}.{dataset_id}.{table_id}", schema=schema)
            try:
                client.create_table(table_ref, exists_ok=True)
            except Exception as exc:
                logger.warning("Could not create table %s: %s", table_id, exc)

        _tables_ready = True
        logger.info("BigQuery analytics tables ready in %s.%s", project, dataset_id)


def _console_log(table: str, row: dict) -> None:
    print(f"[BigQuery mock] {table}: {json.dumps(row, default=str)}")


def _insert_row(table: str, row: dict) -> None:
    _ensure_tables()
    client = _get_client()
    if client is None:
        _console_log(table, row)
        return

    errors = client.insert_rows_json(table, [row])
    if errors:
        logger.error("BigQuery insert errors for %s: %s", table, errors)


async def _insert_row_async(table: str, row: dict) -> None:
    try:
        await asyncio.to_thread(_insert_row, table, row)
    except Exception as exc:
        logger.error("BigQuery insert failed for %s: %s", table, exc)
        _console_log(table, row)


def _query_events_table() -> str:
    return f"{settings.bigquery_project_id}.{settings.bigquery_dataset}.query_events"


def _filing_alerts_table() -> str:
    return f"{settings.bigquery_project_id}.{settings.bigquery_dataset}.filing_alerts"


async def log_query_event(
    user_id: str,
    ticker: str,
    query_text: str,
    days_before_earnings: Optional[int],
    filing_type: Optional[str],
    source_type: str,
    response_time_ms: int,
) -> None:
    """Write a subscriber AI query event to BigQuery."""
    row = {
        "event_id": str(uuid4()),
        "user_id": user_id,
        "ticker": ticker.upper(),
        "query_text": query_text,
        "query_timestamp": datetime.now(timezone.utc).isoformat(),
        "days_before_earnings": days_before_earnings,
        "filing_type": filing_type,
        "source_type": source_type,
        "response_time_ms": response_time_ms,
    }
    await _insert_row_async(_query_events_table(), row)


async def log_alert_event(
    user_id: str,
    ticker: str,
    filing_type: str,
    days_before_earnings: Optional[int],
    material_changes_detected: bool,
    alert_id: Optional[str] = None,
) -> None:
    """Write a filing alert event to BigQuery."""
    row = {
        "alert_id": alert_id or str(uuid4()),
        "user_id": user_id,
        "ticker": ticker.upper(),
        "filing_type": filing_type,
        "alert_timestamp": datetime.now(timezone.utc).isoformat(),
        "days_before_earnings": days_before_earnings,
        "material_changes_detected": material_changes_detected,
    }
    await _insert_row_async(_filing_alerts_table(), row)


def schedule_log_alert_event(
    user_id: str,
    ticker: str,
    filing_type: str,
    days_before_earnings: Optional[int],
    material_changes_detected: bool,
    alert_id: Optional[str] = None,
) -> None:
    """Fire-and-forget alert analytics from worker processes."""
    asyncio.create_task(
        log_alert_event(
            user_id=str(user_id),
            ticker=ticker,
            filing_type=filing_type,
            days_before_earnings=days_before_earnings,
            material_changes_detected=material_changes_detected,
            alert_id=str(alert_id) if alert_id else None,
        )
    )
