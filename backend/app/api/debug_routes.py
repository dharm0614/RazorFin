"""Debug endpoints for local development."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.services.push_notifications import send_push_notification

router = APIRouter(tags=["debug"])


class PushTestRequest(BaseModel):
    user_id: UUID


@router.post("/push-test")
async def push_test(body: PushTestRequest) -> dict:
    result = await send_push_notification(
        user_id=body.user_id,
        title="RazorFin Test",
        body="Your filing intelligence is active.",
        data={"type": "test"},
    )
    if result["devices"] == 0:
        raise HTTPException(
            status_code=404,
            detail="No device tokens registered for this user",
        )
    if result["sent"] == 0:
        raise HTTPException(
            status_code=502,
            detail={"message": "Push delivery failed", "result": result},
        )
    return {"success": True, "result": result}
