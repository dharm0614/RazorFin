"""AI chat query API routes."""

from __future__ import annotations

import logging
import time
import traceback
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_active_subscriber
from backend.app.credits_service import deduct_credit, get_or_create_credits, get_user_plan_type
from backend.app.database import get_db
from backend.app.models import Company, User
from backend.app.rag.pipeline import run_rag_query
from backend.services.analytics import log_query_event

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


class ChatQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    ticker: str = Field(min_length=1, max_length=20)
    filing_type: Optional[str] = None
    filing_id: Optional[str] = None
    source_types: Optional[list[str]] = None


class ChatQueryResponse(BaseModel):
    answer: str
    receipts: list[dict[str, Any]]
    chunks_retrieved: int
    chunks_cited: int
    ticker: str
    question: str
    credits_remaining: Optional[int]
    unlimited: bool
    days_before_earnings: Optional[int]


async def _days_before_earnings(
    db: AsyncSession, ticker: str
) -> Optional[int]:
    company = await db.scalar(select(Company).where(Company.ticker == ticker.upper()))
    if not company or not company.expected_earnings_date:
        return None
    now = datetime.now(timezone.utc)
    earnings = company.expected_earnings_date
    if earnings.tzinfo is None:
        earnings = earnings.replace(tzinfo=timezone.utc)
    return max(0, (earnings - now).days)


def _source_type_label(source_types: Optional[list[str]]) -> str:
    if not source_types:
        return "all"
    return ",".join(source_types)


@router.post("/query", response_model=ChatQueryResponse)
async def chat_query(
    body: ChatQueryRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_active_subscriber),
    db: AsyncSession = Depends(get_db),
) -> ChatQueryResponse:
    ticker = body.ticker.strip().upper()
    plan = await get_user_plan_type(db, user.id)

    if plan != "platinum":
        credit = await get_or_create_credits(db, user.id)
        if credit.credits_remaining <= 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Credits exhausted. Upgrade to Platinum for unlimited queries.",
            )

    credits_remaining: Optional[int] = None
    unlimited = plan == "platinum"

    if plan != "platinum":
        credit = await deduct_credit(db, user.id)
        credits_remaining = credit.credits_remaining
        await db.commit()
    else:
        await db.commit()

    days_before = await _days_before_earnings(db, ticker)
    source_type = _source_type_label(body.source_types)

    start = time.perf_counter()
    try:
        rag_result = await run_rag_query(
            question=body.question,
            ticker=ticker,
            user_id=user.id,
            filing_type=body.filing_type,
            filing_id=body.filing_id,
            source_types=body.source_types,
        )
    except Exception as exc:
        logger.error(
            "chat/query failed user=%s ticker=%s question=%r\n%s",
            user.id,
            ticker,
            body.question[:200],
            traceback.format_exc(),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat query failed: {type(exc).__name__}",
        ) from exc

    response_time_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "chat/query ok ticker=%s chunks_retrieved=%s chunks_cited=%s ms=%s",
        ticker,
        rag_result.get("chunks_retrieved"),
        rag_result.get("chunks_cited"),
        response_time_ms,
    )

    background_tasks.add_task(
        log_query_event,
        str(user.id),
        ticker,
        body.question,
        days_before,
        body.filing_type,
        source_type,
        response_time_ms,
    )

    return ChatQueryResponse(
        answer=rag_result["answer"],
        receipts=rag_result.get("receipts", []),
        chunks_retrieved=rag_result.get("chunks_retrieved", 0),
        chunks_cited=rag_result.get("chunks_cited", 0),
        ticker=ticker,
        question=body.question,
        credits_remaining=credits_remaining,
        unlimited=unlimited,
        days_before_earnings=days_before,
    )
