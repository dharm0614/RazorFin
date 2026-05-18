"""Company profile and pre-earnings brief API routes."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Optional

import anthropic
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.health_scores import get_health_score_color
from backend.app.models import Alert, Chunk, Company, Filing, HealthScore, User
from backend.app.redis_client import get_redis

router = APIRouter(tags=["companies"])

EARNINGS_BRIEF_TTL_SECONDS = 24 * 60 * 60
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")


class FilingHistoryItem(BaseModel):
    id: str
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    processing_status: str
    fiscal_period: Optional[str]


class HealthScoreHistoryItem(BaseModel):
    score: Optional[float]
    previous_score: Optional[float]
    calculated_at: datetime
    filing_id: Optional[str]


class RecentAlertItem(BaseModel):
    id: str
    alert_type: Optional[str]
    summary: Optional[str]
    delivered_at: Optional[datetime]


class CompanyProfileResponse(BaseModel):
    ticker: str
    company_name: Optional[str]
    cik_number: Optional[str]
    build_status: str
    last_filing_date: Optional[datetime]
    current_health_score: Optional[float]
    health_score_color: Optional[str]
    health_score_history: list[HealthScoreHistoryItem]
    recent_alerts: list[RecentAlertItem]
    upcoming_earnings: Optional[datetime]
    filing_history: list[FilingHistoryItem]


class EarningsBriefSection(BaseModel):
    title: str
    content: str


class EarningsBriefResponse(BaseModel):
    ticker: str
    generated_at: datetime
    cached: bool
    what_changed: EarningsBriefSection
    questions_to_answer: EarningsBriefSection
    key_metrics: EarningsBriefSection


def _brief_cache_key(ticker: str) -> str:
    return f"earnings_brief:{ticker.upper()}"


async def _generate_earnings_brief(ticker: str, db: AsyncSession) -> dict[str, Any]:
    filings_result = await db.execute(
        select(Filing)
        .where(Filing.ticker == ticker, Filing.processing_status == "complete")
        .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
        .limit(3)
    )
    filings = list(filings_result.scalars().all())
    if not filings:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No processed filings found for {ticker}",
        )

    filing_ids = [f.id for f in filings]
    chunks_result = await db.execute(
        select(Chunk)
        .where(Chunk.filing_id.in_(filing_ids))
        .order_by(Chunk.filing_id, Chunk.chunk_index)
        .limit(80)
    )
    chunks = list(chunks_result.scalars().all())

    context_parts = [
        f"Analyze upcoming earnings for {ticker} based on these SEC filing excerpts.",
        "Identify exactly 3 specific things to watch for in the upcoming earnings call.",
        "",
        "FILING EXCERPTS:",
    ]
    for chunk in chunks:
        context_parts.append(
            f"\n[{chunk.section_name or 'General'} | filing {chunk.filing_id}]\n"
            f"{(chunk.raw_text or '')[:2500]}"
        )

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1500,
        system=(
            "You are a forensic financial analyst preparing a pre-earnings brief. "
            "Respond with three clearly labeled sections using these exact headers on their own lines:\n"
            "WHAT CHANGED IN RECENT FILINGS:\n"
            "QUESTIONS THE EARNINGS CALL SHOULD ANSWER:\n"
            "KEY METRICS TO COMPARE:\n"
            "Be specific and cite filing evidence."
        ),
        messages=[{"role": "user", "content": "\n".join(context_parts)}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")

    def _section(header: str, fallback: str) -> str:
        pattern = rf"{re.escape(header)}\s*(.*?)(?=\n[A-Z][A-Z\s]+:|$)"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else fallback

    return {
        "ticker": ticker,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cached": False,
        "what_changed": {
            "title": "What changed in recent filings",
            "content": _section(
                "WHAT CHANGED IN RECENT FILINGS:",
                text[:600],
            ),
        },
        "questions_to_answer": {
            "title": "Questions the earnings call should answer",
            "content": _section(
                "QUESTIONS THE EARNINGS CALL SHOULD ANSWER:",
                "Review management guidance and risk factor updates.",
            ),
        },
        "key_metrics": {
            "title": "Key metrics to compare",
            "content": _section(
                "KEY METRICS TO COMPARE:",
                "Compare revenue growth, margins, and cash flow to prior quarter.",
            ),
        },
    }


@router.get("/{ticker}/profile", response_model=CompanyProfileResponse)
async def company_profile(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CompanyProfileResponse:
    _ = user
    ticker = ticker.upper()
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {ticker} not found",
        )

    history_result = await db.execute(
        select(HealthScore)
        .where(HealthScore.ticker == ticker)
        .order_by(desc(HealthScore.calculated_at))
        .limit(12)
    )
    history = [
        HealthScoreHistoryItem(
            score=h.score,
            previous_score=h.previous_score,
            calculated_at=h.calculated_at,
            filing_id=str(h.filing_id) if h.filing_id else None,
        )
        for h in history_result.scalars().all()
    ]

    alerts_result = await db.execute(
        select(Alert)
        .where(Alert.ticker == ticker)
        .order_by(desc(Alert.delivered_at).nulls_last())
        .limit(5)
    )
    recent_alerts = [
        RecentAlertItem(
            id=str(a.id),
            alert_type=a.alert_type,
            summary=a.summary,
            delivered_at=a.delivered_at,
        )
        for a in alerts_result.scalars().all()
    ]

    filings_result = await db.execute(
        select(Filing)
        .where(Filing.ticker == ticker)
        .order_by(desc(Filing.filed_at).nulls_last())
        .limit(10)
    )
    filing_history = [
        FilingHistoryItem(
            id=str(f.id),
            filing_type=f.filing_type,
            filed_at=f.filed_at,
            processing_status=f.processing_status,
            fiscal_period=f.fiscal_period,
        )
        for f in filings_result.scalars().all()
    ]

    score = company.current_health_score
    return CompanyProfileResponse(
        ticker=company.ticker,
        company_name=company.company_name,
        cik_number=company.cik_number,
        build_status=company.build_status,
        last_filing_date=company.last_filing_date,
        current_health_score=score,
        health_score_color=get_health_score_color(score) if score is not None else None,
        health_score_history=history,
        recent_alerts=recent_alerts,
        upcoming_earnings=company.expected_earnings_date,
        filing_history=filing_history,
    )


@router.get("/{ticker}/earnings-brief", response_model=EarningsBriefResponse)
async def earnings_brief(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EarningsBriefResponse:
    _ = user
    ticker = ticker.upper()
    redis = get_redis()
    cache_key = _brief_cache_key(ticker)
    cached = await redis.get(cache_key)
    if cached:
        raw = cached.decode("utf-8") if isinstance(cached, bytes) else cached
        data = json.loads(raw)
        data["cached"] = True
        return EarningsBriefResponse(
            ticker=data["ticker"],
            generated_at=datetime.fromisoformat(data["generated_at"]),
            cached=True,
            what_changed=EarningsBriefSection(**data["what_changed"]),
            questions_to_answer=EarningsBriefSection(**data["questions_to_answer"]),
            key_metrics=EarningsBriefSection(**data["key_metrics"]),
        )

    brief = await _generate_earnings_brief(ticker, db)
    await redis.set(cache_key, json.dumps(brief), ex=EARNINGS_BRIEF_TTL_SECONDS)

    return EarningsBriefResponse(
        ticker=brief["ticker"],
        generated_at=datetime.fromisoformat(brief["generated_at"]),
        cached=False,
        what_changed=EarningsBriefSection(**brief["what_changed"]),
        questions_to_answer=EarningsBriefSection(**brief["questions_to_answer"]),
        key_metrics=EarningsBriefSection(**brief["key_metrics"]),
    )
