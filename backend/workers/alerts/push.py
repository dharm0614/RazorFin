"""Push notification delivery (APNs + FCM) with console fallback for local testing."""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

import httpx
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal
from backend.app.models import DeviceToken

logger = logging.getLogger(__name__)

APNS_HOST = os.getenv("APNS_HOST", "https://api.sandbox.push.apple.com")
APNS_KEY_ID = os.getenv("APNS_KEY_ID", "").strip()
APNS_TEAM_ID = os.getenv("APNS_TEAM_ID", "").strip()
APNS_BUNDLE_ID = os.getenv("APNS_BUNDLE_ID", "").strip()
APNS_KEY_PATH = os.getenv("APNS_KEY_PATH", "").strip()

FCM_PROJECT_ID = os.getenv("FCM_PROJECT_ID", "").strip()
FCM_CREDENTIALS_PATH = os.getenv("FCM_CREDENTIALS_PATH", "").strip()


def _apns_configured() -> bool:
    return all([APNS_KEY_ID, APNS_TEAM_ID, APNS_BUNDLE_ID, APNS_KEY_PATH]) and Path(
        APNS_KEY_PATH
    ).exists()


def _fcm_configured() -> bool:
    return bool(FCM_PROJECT_ID and FCM_CREDENTIALS_PATH and Path(FCM_CREDENTIALS_PATH).exists())


def _console_push(platform: str, device_token: str, title: str, body: str, data: dict[str, Any]) -> None:
    logger.info(
        "[PUSH:%s] token=%s…%s | title=%r | body=%r | data=%s",
        platform,
        device_token[:8] if device_token else "",
        device_token[-4:] if len(device_token) > 12 else "",
        title,
        body,
        json.dumps(data),
    )
    print(
        f"\n--- {platform} PUSH (console fallback) ---\n"
        f"Token: {device_token}\n"
        f"Title: {title}\n"
        f"Body: {body}\n"
        f"Data: {json.dumps(data, indent=2)}\n"
    )


def _build_apns_jwt() -> str:
    """Build APNs provider JWT from .p8 key (ES256)."""
    import jwt  # PyJWT — install if missing; fallback handled by caller

    with open(APNS_KEY_PATH, "r", encoding="utf-8") as key_file:
        private_key = key_file.read()

    headers = {"alg": "ES256", "kid": APNS_KEY_ID}
    payload = {"iss": APNS_TEAM_ID, "iat": int(time.time())}
    return jwt.encode(payload, private_key, algorithm="ES256", headers=headers)


async def send_ios_push(
    device_token: str,
    title: str,
    body: str,
    data: dict[str, Any],
) -> bool:
    """Send iOS push via APNs HTTP/2; logs to console when credentials are not configured."""
    if not _apns_configured():
        _console_push("iOS", device_token, title, body, data)
        return True

    try:
        auth_token = _build_apns_jwt()
    except Exception as exc:
        logger.warning("APNs JWT build failed (%s); using console fallback", exc)
        _console_push("iOS", device_token, title, body, data)
        return True

    url = f"{APNS_HOST}/3/device/{device_token}"
    headers = {
        "authorization": f"bearer {auth_token}",
        "apns-topic": APNS_BUNDLE_ID,
        "apns-push-type": "alert",
        "apns-priority": "10",
    }
    payload = {
        "aps": {
            "alert": {"title": title, "body": body},
            "sound": "default",
        },
        **data,
    }

    async with httpx.AsyncClient(http2=True, timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)

    if response.status_code == 200:
        logger.info("APNs push delivered to %s…", device_token[:8])
        return True

    logger.error("APNs push failed (%s): %s", response.status_code, response.text)
    _console_push("iOS", device_token, title, body, data)
    return False


async def send_android_push(
    device_token: str,
    title: str,
    body: str,
    data: dict[str, Any],
) -> bool:
    """Send Android push via FCM HTTP v1; logs to console when Firebase is not configured."""
    if not _fcm_configured():
        _console_push("Android", device_token, title, body, data)
        return True

    try:
        from google.oauth2 import service_account
        import google.auth.transport.requests as google_requests
    except ImportError:
        logger.warning("google-auth not installed; using console fallback for FCM")
        _console_push("Android", device_token, title, body, data)
        return True

    credentials = service_account.Credentials.from_service_account_file(
        FCM_CREDENTIALS_PATH,
        scopes=["https://www.googleapis.com/auth/firebase.messaging"],
    )
    credentials.refresh(google_requests.Request())
    access_token = credentials.token

    url = f"https://fcm.googleapis.com/v1/projects/{FCM_PROJECT_ID}/messages:send"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    message = {
        "message": {
            "token": device_token,
            "notification": {"title": title, "body": body},
            "data": {k: str(v) for k, v in data.items()},
        }
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=message)

    if response.status_code == 200:
        logger.info("FCM push delivered to %s…", device_token[:8])
        return True

    logger.error("FCM push failed (%s): %s", response.status_code, response.text)
    _console_push("Android", device_token, title, body, data)
    return False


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
    """
    Send push to all devices for a user. Returns count of delivery attempts.
    """
    if title is None:
        title = f"{ticker} {filing_type} Material Change Detected"
    if body is None:
        summary_text = (summary or "").strip()
        preview = summary_text[:100]
        if len(summary_text) > 100:
            preview += "…"
        body = f"{preview} Tap to see the exact passage."

    data = {
        "alert_id": str(alert_id),
        "ticker": ticker,
        "filing_type": filing_type,
        "type": "filing_alert",
    }

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(DeviceToken).where(DeviceToken.user_id == user_id)
        )
        tokens = list(result.scalars().all())

    if not tokens:
        logger.info(
            "No device tokens for user %s — logging push to console",
            user_id,
        )
        _console_push("NONE", "no-device", title, body, data)
        return 0

    sent = 0
    for row in tokens:
        platform = (row.platform or "").lower()
        token = row.token or ""
        if not token:
            continue
        if platform in ("ios", "iphone", "apple"):
            await send_ios_push(token, title, body, data)
        elif platform in ("android", "fcm", "google"):
            await send_android_push(token, title, body, data)
        else:
            _console_push(platform or "unknown", token, title, body, data)
        sent += 1

    return sent
