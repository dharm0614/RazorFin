"""Push notification delivery — delegates to backend.services.push_notifications."""

from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

from backend.services.push_notifications import send_push_notification


async def send_alert_push(
    user_id: UUID,
    alert_id: UUID,
    ticker: str,
    filing_type: str,
    summary: str,
    *,
    title: Optional[str] = None,
    body: Optional[str] = None,
) -> int:
    """Send push for an alert. Returns count of successful deliveries."""
    if title is None:
        title = f"{ticker} — {filing_type}"
    if body is None:
        summary_text = (summary or "").strip()
        preview = summary_text[:100]
        if len(summary_text) > 100:
            preview += "…"
        body = f"{preview} Tap to see the exact passage."

    data: dict[str, Any] = {
        "alert_id": str(alert_id),
        "ticker": ticker,
        "filing_type": filing_type,
        "type": "filing_alert",
    }
    result = await send_push_notification(user_id, title, body, data)
    return int(result.get("sent", 0))
