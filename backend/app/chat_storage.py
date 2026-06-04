"""Persist AI chat sessions and messages per user."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import ChatMessage, ChatSession


def title_from_question(question: str, max_len: int = 80) -> str:
    text = " ".join(question.split())
    if len(text) <= max_len:
        return text or "Chat"
    return text[: max_len - 1].rstrip() + "…"


def receipts_for_json(receipts: list[dict[str, Any]], limit: int = 25) -> list[dict[str, Any]]:
    """Trim receipt payloads so SSE/JSON responses stay small and serializable."""
    out: list[dict[str, Any]] = []
    for row in receipts[:limit]:
        safe = dict(row)
        raw = safe.get("chunk_raw_text")
        if isinstance(raw, str) and len(raw) > 1500:
            safe["chunk_raw_text"] = raw[:1500]
        for key, val in list(safe.items()):
            if isinstance(val, uuid.UUID):
                safe[key] = str(val)
        out.append(safe)
    return out


async def list_sessions(
    db: AsyncSession, user_id: uuid.UUID, limit: int = 50
) -> list[ChatSession]:
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == user_id)
        .order_by(desc(ChatSession.updated_at))
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_session(
    db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID
) -> Optional[ChatSession]:
    return await db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
        )
    )


async def get_session_messages(
    db: AsyncSession, session_id: uuid.UUID
) -> list[ChatMessage]:
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
    )
    return list(result.scalars().all())


async def resolve_session(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: Optional[uuid.UUID],
    question: str,
    ticker: str,
    context_type: Optional[str],
) -> ChatSession:
    if session_id:
        existing = await get_session(db, user_id, session_id)
        if existing is not None:
            return existing

    session = ChatSession(
        user_id=user_id,
        title=title_from_question(question),
        ticker=ticker,
        context_type=context_type,
    )
    db.add(session)
    await db.flush()
    return session


async def persist_chat_turn(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: Optional[uuid.UUID],
    question: str,
    answer: str,
    receipts: list[dict[str, Any]],
    ticker: str,
    context_type: Optional[str],
) -> uuid.UUID:
    """Store user + assistant messages; return session id."""
    session = await resolve_session(
        db, user_id, session_id, question, ticker, context_type
    )
    now = datetime.now(timezone.utc)
    session.updated_at = now
    if session.title == "Chat" or not session.title.strip():
        session.title = title_from_question(question)

    db.add(
        ChatMessage(
            session_id=session.id,
            role="user",
            content=question,
        )
    )
    db.add(
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content=answer,
            receipts=receipts_for_json(receipts) or None,
        )
    )
    await db.commit()
    return session.id
