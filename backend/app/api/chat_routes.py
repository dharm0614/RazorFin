"""AI chat query API routes."""

from __future__ import annotations

import json
import logging
import time
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_active_subscriber
from backend.app.chat_storage import (
    get_session,
    get_session_messages,
    list_sessions,
    persist_chat_turn,
    receipts_for_json,
)
from backend.app.credits_service import deduct_credit, get_or_create_credits, get_user_plan_type
from backend.app.database import get_db
from backend.app.models import Company, User
from backend.app.rag.context_chat import (
    finalize_chat_answer,
    prepare_chat,
    run_contextual_rag_query,
    stream_chat_completion,
)
from backend.services.analytics import log_query_event

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


class ConversationTurn(BaseModel):
    role: str
    content: str


class ChatQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    ticker: Optional[str] = Field(default=None, max_length=20)
    context_type: Optional[str] = None
    context_data: Optional[dict[str, Any]] = None
    conversation_history: Optional[list[ConversationTurn]] = None
    filing_type: Optional[str] = None
    filing_id: Optional[str] = None
    source_types: Optional[list[str]] = None
    session_id: Optional[str] = None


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
    session_id: Optional[str] = None


class ChatSessionSummary(BaseModel):
    id: str
    title: str
    ticker: str
    context_type: Optional[str]
    updated_at: str
    preview: Optional[str] = None


class ChatSessionMessage(BaseModel):
    id: str
    role: str
    content: str
    receipts: Optional[list[dict[str, Any]]] = None
    created_at: str


class ChatSessionDetail(BaseModel):
    id: str
    title: str
    ticker: str
    context_type: Optional[str]
    messages: list[ChatSessionMessage]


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


def _resolve_ticker(body: ChatQueryRequest) -> str:
    if body.context_type == "portfolio":
        return "PORTFOLIO"
    if body.context_type == "watchlist":
        return "WATCHLIST"
    if body.context_type in ("comparison", "compare"):
        return "COMPARE"
    ticker_raw = (body.ticker or "").strip().upper()
    if ticker_raw == "PORTFOLIO":
        return "PORTFOLIO"
    if not ticker_raw and body.context_data:
        ticker_raw = str(body.context_data.get("ticker") or "").strip().upper()
    if not ticker_raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ticker is required",
        )
    return ticker_raw


def _parse_session_id(raw: Optional[str]) -> Optional[uuid.UUID]:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except ValueError:
        return None


def _history_payload(
    body: ChatQueryRequest,
) -> Optional[list[dict[str, str]]]:
    if not body.conversation_history:
        return None
    return [{"role": t.role, "content": t.content} for t in body.conversation_history]


async def _charge_query_credit(
    db: AsyncSession, user: User
) -> tuple[Optional[int], bool]:
    plan = await get_user_plan_type(db, user.id)
    if plan != "platinum":
        credit = await get_or_create_credits(db, user.id)
        if credit.credits_remaining <= 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Credits exhausted. Upgrade to Platinum for unlimited queries.",
            )
        credit = await deduct_credit(db, user.id)
        await db.commit()
        return credit.credits_remaining, False
    await db.commit()
    return None, True


@router.get("/sessions", response_model=list[ChatSessionSummary])
async def chat_sessions_list(
    user: User = Depends(get_active_subscriber),
    db: AsyncSession = Depends(get_db),
) -> list[ChatSessionSummary]:
    rows = await list_sessions(db, user.id)
    out: list[ChatSessionSummary] = []
    for session in rows:
        updated = session.updated_at
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        out.append(
            ChatSessionSummary(
                id=str(session.id),
                title=session.title,
                ticker=session.ticker,
                context_type=session.context_type,
                updated_at=updated.isoformat(),
                preview=None,
            )
        )
    return out


@router.get("/sessions/{session_id}", response_model=ChatSessionDetail)
async def chat_session_detail(
    session_id: str,
    user: User = Depends(get_active_subscriber),
    db: AsyncSession = Depends(get_db),
) -> ChatSessionDetail:
    sid = _parse_session_id(session_id)
    if sid is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    session = await get_session(db, user.id, sid)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    messages = await get_session_messages(db, sid)
    return ChatSessionDetail(
        id=str(session.id),
        title=session.title,
        ticker=session.ticker,
        context_type=session.context_type,
        messages=[
            ChatSessionMessage(
                id=str(m.id),
                role=m.role,
                content=m.content,
                receipts=m.receipts if isinstance(m.receipts, list) else None,
                created_at=m.created_at.isoformat(),
            )
            for m in messages
        ],
    )


@router.post("/query", response_model=ChatQueryResponse)
async def chat_query(
    body: ChatQueryRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_active_subscriber),
    db: AsyncSession = Depends(get_db),
) -> ChatQueryResponse:
    ticker_raw = _resolve_ticker(body)
    credits_remaining, unlimited = await _charge_query_credit(db, user)
    days_before = await _days_before_earnings(db, ticker_raw)
    source_type = _source_type_label(body.source_types)
    history = _history_payload(body)

    start = time.perf_counter()
    try:
        rag_result = await run_contextual_rag_query(
            question=body.question,
            ticker=ticker_raw,
            user_id=user.id,
            context_type=body.context_type,
            context_data=body.context_data,
            conversation_history=history,
            filing_type=body.filing_type,
            filing_id=body.filing_id,
            source_types=body.source_types,
            db=db,
        )
    except Exception as exc:
        logger.error(
            "chat/query failed user=%s ticker=%s context=%s question=%r\n%s",
            user.id,
            ticker_raw,
            body.context_type,
            body.question[:200],
            traceback.format_exc(),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat query failed: {type(exc).__name__}",
        ) from exc

    response_time_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "chat/query ok ticker=%s context=%s chunks_retrieved=%s chunks_cited=%s ms=%s",
        ticker_raw,
        body.context_type,
        rag_result.get("chunks_retrieved"),
        rag_result.get("chunks_cited"),
        response_time_ms,
    )

    background_tasks.add_task(
        log_query_event,
        str(user.id),
        ticker_raw,
        body.question,
        days_before,
        body.filing_type,
        source_type,
        response_time_ms,
    )

    saved_session_id: Optional[str] = None
    answer_text = (rag_result.get("answer") or "").strip()
    if answer_text:
        try:
            sid = await persist_chat_turn(
                db,
                user.id,
                _parse_session_id(body.session_id),
                body.question,
                answer_text,
                rag_result.get("receipts", []),
                ticker_raw,
                body.context_type,
            )
            saved_session_id = str(sid)
        except Exception:
            logger.exception("chat/query persist failed user=%s", user.id)

    return ChatQueryResponse(
        answer=rag_result["answer"],
        receipts=receipts_for_json(rag_result.get("receipts", [])),
        chunks_retrieved=rag_result.get("chunks_retrieved", 0),
        chunks_cited=rag_result.get("chunks_cited", 0),
        ticker=ticker_raw,
        question=body.question,
        credits_remaining=credits_remaining,
        unlimited=unlimited,
        days_before_earnings=days_before,
        session_id=saved_session_id,
    )


@router.post("/stream")
async def chat_stream(
    body: ChatQueryRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_active_subscriber),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    ticker_raw = _resolve_ticker(body)
    credits_remaining, unlimited = await _charge_query_credit(db, user)
    days_before = await _days_before_earnings(db, ticker_raw)
    source_type = _source_type_label(body.source_types)
    history = _history_payload(body)

    start = time.perf_counter()

    try:
        prepared = await prepare_chat(
            question=body.question,
            ticker=ticker_raw,
            context_type=body.context_type,
            context_data=body.context_data,
            conversation_history=history,
            filing_type=body.filing_type,
            filing_id=body.filing_id,
            source_types=body.source_types,
            user_id=user.id,
            db=db,
        )
    except Exception as exc:
        logger.error(
            "chat/stream prepare failed user=%s ticker=%s\n%s",
            user.id,
            ticker_raw,
            traceback.format_exc(),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat prepare failed: {type(exc).__name__}",
        ) from exc

    async def event_generator() -> AsyncIterator[str]:
        answer_parts: list[str] = []
        try:
            async for text in stream_chat_completion(prepared):
                answer_parts.append(text)
                yield f"data: {json.dumps({'text': text})}\n\n"

            full_answer = "".join(answer_parts)
            receipts: list[dict[str, Any]] = []
            chunks_retrieved = prepared.chunks_retrieved
            chunks_cited = 0
            try:
                result = await finalize_chat_answer(
                    full_answer,
                    prepared.chunks,
                    prepared.chunks_retrieved,
                    prepared.ticker,
                    body.question,
                    db=db,
                )
                receipts = result.get("receipts", [])
                chunks_retrieved = result.get("chunks_retrieved", chunks_retrieved)
                chunks_cited = result.get("chunks_cited", 0)
            except Exception:
                logger.exception(
                    "chat/stream finalize failed user=%s ticker=%s",
                    user.id,
                    ticker_raw,
                )

            safe_receipts = receipts_for_json(receipts)
            saved_session_id: Optional[str] = None
            if full_answer.strip():
                try:
                    sid = await persist_chat_turn(
                        db,
                        user.id,
                        _parse_session_id(body.session_id),
                        body.question,
                        full_answer.strip(),
                        receipts,
                        ticker_raw,
                        body.context_type,
                    )
                    saved_session_id = str(sid)
                except Exception:
                    logger.exception("chat/stream persist failed user=%s", user.id)

            done_payload = {
                "type": "done",
                "receipts": safe_receipts,
                "chunks_retrieved": chunks_retrieved,
                "chunks_cited": chunks_cited,
                "credits_remaining": credits_remaining,
                "unlimited": unlimited,
                "session_id": saved_session_id,
            }
            yield f"data: {json.dumps(done_payload)}\n\n"
            yield "data: [DONE]\n\n"

            response_time_ms = int((time.perf_counter() - start) * 1000)
            background_tasks.add_task(
                log_query_event,
                str(user.id),
                ticker_raw,
                body.question,
                days_before,
                body.filing_type,
                source_type,
                response_time_ms,
            )
        except Exception as exc:
            logger.error(
                "chat/stream generate failed user=%s ticker=%s\n%s",
                user.id,
                ticker_raw,
                traceback.format_exc(),
            )
            if answer_parts:
                partial = "".join(answer_parts).strip()
                if partial:
                    try:
                        await persist_chat_turn(
                            db,
                            user.id,
                            _parse_session_id(body.session_id),
                            body.question,
                            partial,
                            [],
                            ticker_raw,
                            body.context_type,
                        )
                    except Exception:
                        logger.exception("chat/stream partial persist failed")
                    yield f"data: {json.dumps({'type': 'done', 'receipts': [], 'chunks_retrieved': prepared.chunks_retrieved, 'chunks_cited': 0, 'credits_remaining': credits_remaining, 'unlimited': unlimited, 'session_id': None})}\n\n"
                    yield "data: [DONE]\n\n"
                    return
            yield f"data: {json.dumps({'type': 'error', 'detail': type(exc).__name__})}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
