"""APNs + Firebase Cloud Messaging push delivery for RazorFin."""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import jwt
from firebase_admin import credentials, initialize_app, messaging
from sqlalchemy import delete, select

from backend.app.database import AsyncSessionLocal
from backend.app.models import DeviceToken
from backend.app.notification_preferences import (
    preference_key_for_push,
    user_accepts_notification,
)
from config import settings

logger = logging.getLogger(__name__)

_firebase_initialized = False


def _ensure_firebase() -> bool:
    global _firebase_initialized
    cred_path = settings.firebase_credentials or settings.google_application_credentials
    if not cred_path or not Path(cred_path).exists():
        return False
    if not _firebase_initialized:
        cred = credentials.Certificate(cred_path)
        initialize_app(cred)
        _firebase_initialized = True
    return True


def _apns_configured() -> bool:
    return all(
        [
            settings.apns_key_id,
            settings.apns_team_id,
            settings.apns_bundle_id,
            settings.apns_key_path,
            Path(settings.apns_key_path).exists(),
        ]
    )


def _build_apns_jwt() -> str:
    with open(settings.apns_key_path, encoding="utf-8") as key_file:
        private_key = key_file.read()
    headers = {"alg": "ES256", "kid": settings.apns_key_id}
    payload = {"iss": settings.apns_team_id, "iat": int(time.time())}
    return jwt.encode(payload, private_key, algorithm="ES256", headers=headers)


def _stringify_data(data: dict[str, Any]) -> dict[str, str]:
    return {k: str(v) for k, v in data.items() if v is not None}


async def _delete_token(token_id: UUID) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(delete(DeviceToken).where(DeviceToken.id == token_id))
        await session.commit()


def _native_token(row: DeviceToken) -> str | None:
    return (row.device_token or row.token or "").strip() or None


async def _send_apns(device_token: str, title: str, body: str, data: dict[str, Any]) -> tuple[bool, bool]:
    """Send iOS push. Returns (success, should_delete_token)."""
    if not _apns_configured():
        logger.warning("APNs not configured; skipping iOS push")
        return False, False

    auth_token = _build_apns_jwt()
    url = f"{settings.apns_host.rstrip('/')}/3/device/{device_token}"
    headers = {
        "authorization": f"bearer {auth_token}",
        "apns-topic": settings.apns_bundle_id,
        "apns-push-type": "alert",
        "apns-priority": "10",
    }
    payload = {
        "aps": {
            "alert": {"title": title, "body": body},
            "sound": "default",
            "badge": 1,
        },
        **_stringify_data(data),
    }

    async with httpx.AsyncClient(http2=True, timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)

    if response.status_code == 200:
        return True, False

    should_delete = response.status_code in (400, 410)
    logger.error("APNs push failed (%s): %s", response.status_code, response.text)
    return False, should_delete


def _send_fcm_sync(device_token: str, title: str, body: str, data: dict[str, Any]) -> tuple[bool, bool]:
    """Send Android push via firebase-admin (sync). Returns (success, should_delete_token)."""
    if not _ensure_firebase():
        logger.warning("Firebase not configured; skipping Android push")
        return False, False

    message = messaging.Message(
        token=device_token,
        notification=messaging.Notification(title=title, body=body),
        data=_stringify_data(data),
    )
    try:
        messaging.send(message)
        return True, False
    except messaging.UnregisteredError:
        return False, True
    except messaging.SenderIdMismatchError:
        return False, True
    except Exception as exc:
        err = str(exc).lower()
        should_delete = "unregistered" in err or "not found" in err or "invalid" in err
        logger.error("FCM push failed: %s", exc)
        return False, should_delete


async def send_push_notification(
    user_id: UUID,
    title: str,
    body: str,
    data: dict[str, Any] | None = None,
    *,
    notification_type: str | None = None,
) -> dict[str, Any]:
    """
    Send push notifications to all registered devices for a user.
    iOS tokens use APNs; Android tokens use Firebase.
    """
    payload = data or {}
    ticker = payload.get("ticker", "")
    push_type = notification_type or (
        payload.get("type") if isinstance(payload.get("type"), str) else None
    )
    preference_key = preference_key_for_push(push_type)
    if preference_key and not await user_accepts_notification(user_id, preference_key):
        logger.info(
            "push skipped user_id=%s ticker=%s type=%s (preference disabled)",
            user_id,
            ticker or "-",
            preference_key,
        )
        return {
            "user_id": str(user_id),
            "ticker": ticker,
            "devices": 0,
            "sent": 0,
            "failed": 0,
            "deleted_tokens": 0,
            "skipped": True,
            "reason": "preference_disabled",
        }

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(DeviceToken).where(DeviceToken.user_id == user_id)
        )
        rows = list(result.scalars().all())

    summary: dict[str, Any] = {
        "user_id": str(user_id),
        "ticker": ticker,
        "devices": len(rows),
        "sent": 0,
        "failed": 0,
        "deleted_tokens": 0,
    }

    if not rows:
        logger.info(
            "push user_id=%s ticker=%s success=no_devices devices=0",
            user_id,
            ticker or "-",
        )
        return summary

    for row in rows:
        token = _native_token(row)
        if not token:
            continue

        platform = (row.platform or "").lower()
        success = False
        should_delete = False

        if platform in ("ios", "iphone", "apple"):
            success, should_delete = await _send_apns(token, title, body, payload)
        elif platform in ("android", "fcm", "google"):
            success, should_delete = await asyncio.to_thread(
                _send_fcm_sync, token, title, body, payload
            )
        else:
            logger.warning("Unknown platform %r for user %s", row.platform, user_id)
            summary["failed"] += 1
            continue

        if should_delete:
            await _delete_token(row.id)
            summary["deleted_tokens"] += 1

        if success:
            summary["sent"] += 1
            logger.info(
                "push user_id=%s ticker=%s platform=%s success=true",
                user_id,
                ticker or "-",
                platform,
            )
        else:
            summary["failed"] += 1
            logger.info(
                "push user_id=%s ticker=%s platform=%s success=false",
                user_id,
                ticker or "-",
                platform,
            )

    return summary
