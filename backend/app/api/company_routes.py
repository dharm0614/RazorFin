"""Company profile and pre-earnings brief API routes."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

import anthropic
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.health_scores import (
    HEALTH_SCORE_DISCLAIMER,
    get_health_score_color,
    get_health_score_label,
)
from backend.app.models import (
    Alert,
    Chunk,
    Company,
    Filing,
    HealthScore,
    InsiderTransaction,
    Transcript,
    User,
)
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


class RecentTranscriptItem(BaseModel):
    id: str
    fiscal_quarter: Optional[str]
    fiscal_year: Optional[int]
    earnings_date: Optional[datetime]
    call_type: str


class InsiderActivityItem(BaseModel):
    id: str
    filer_name: Optional[str]
    filer_title: Optional[str]
    transaction_type: str
    total_value: Optional[float]
    transaction_date: Optional[datetime]
    significance: Optional[str]
    summary: Optional[str]


class CompanyProfileResponse(BaseModel):
    ticker: str
    company_name: Optional[str]
    cik_number: Optional[str]
    build_status: str
    last_filing_date: Optional[datetime]
    current_health_score: Optional[float]
    health_score_label: Optional[str]
    health_score_color: Optional[str]
    health_score_disclaimer: str
    health_score_insufficient_data: bool
    health_score_positive_signals: list[str]
    health_score_negative_signals: list[str]
    health_score_history: list[HealthScoreHistoryItem]
    recent_alerts: list[RecentAlertItem]
    upcoming_earnings: Optional[datetime]
    filing_history: list[FilingHistoryItem]
    recent_transcripts: list[RecentTranscriptItem]
    insider_activity: list[InsiderActivityItem]
    insider_sentiment: Optional[str]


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
    history_rows = list(history_result.scalars().all())
    history = [
        HealthScoreHistoryItem(
            score=h.score,
            previous_score=h.previous_score,
            calculated_at=h.calculated_at,
            filing_id=str(h.filing_id) if h.filing_id else None,
        )
        for h in history_rows
    ]
    latest_health = history_rows[0] if history_rows else None
    insufficient = bool(latest_health and latest_health.insufficient_data)
    positive_signals: list[str] = []
    negative_signals: list[str] = []
    if latest_health and not insufficient:
        if isinstance(latest_health.positive_signals, list):
            positive_signals = [str(s) for s in latest_health.positive_signals[:3]]
        if isinstance(latest_health.negative_signals, list):
            negative_signals = [str(s) for s in latest_health.negative_signals[:3]]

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

    transcripts_result = await db.execute(
        select(Transcript)
        .where(Transcript.ticker == ticker, Transcript.processing_status == "complete")
        .order_by(desc(Transcript.earnings_date).nulls_last())
        .limit(4)
    )
    recent_transcripts = [
        RecentTranscriptItem(
            id=str(t.id),
            fiscal_quarter=t.fiscal_quarter,
            fiscal_year=t.fiscal_year,
            earnings_date=t.earnings_date,
            call_type=t.call_type,
        )
        for t in transcripts_result.scalars().all()
    ]

    since_90 = datetime.now(timezone.utc) - timedelta(days=90)
    insider_90_result = await db.execute(
        select(InsiderTransaction).where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= since_90,
        )
    )
    rows_90 = list(insider_90_result.scalars().all())
    buy_vol = sum(
        r.total_value or 0 for r in rows_90 if (r.transaction_type or "").upper() == "P"
    )
    sell_vol = sum(
        r.total_value or 0 for r in rows_90 if (r.transaction_type or "").upper() == "S"
    )
    insider_sentiment = "bullish" if buy_vol >= sell_vol else "bearish"

    insider_result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.significance.in_(("high", "medium")),
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(5)
    )
    insider_activity = [
        InsiderActivityItem(
            id=str(row.id),
            filer_name=row.filer_name,
            filer_title=row.filer_title,
            transaction_type="Buy" if (row.transaction_type or "").upper() == "P" else "Sell",
            total_value=row.total_value,
            transaction_date=row.transaction_date,
            significance=row.significance,
            summary=row.summary,
        )
        for row in insider_result.scalars().all()
    ]

    score = company.current_health_score
    label = (
        (latest_health.score_label if latest_health and latest_health.score_label else None)
        or company.health_score_label
        or (get_health_score_label(score) if score is not None else None)
    )
    color = (
        latest_health.score_color
        if latest_health and latest_health.score_color
        else (get_health_score_color(score) if score is not None else None)
    )
    return CompanyProfileResponse(
        ticker=company.ticker,
        company_name=company.company_name,
        cik_number=company.cik_number,
        build_status=company.build_status,
        last_filing_date=company.last_filing_date,
        current_health_score=score,
        health_score_label=label,
        health_score_color=color,
        health_score_disclaimer=HEALTH_SCORE_DISCLAIMER,
        health_score_insufficient_data=insufficient,
        health_score_positive_signals=positive_signals,
        health_score_negative_signals=negative_signals,
        health_score_history=history,
        recent_alerts=recent_alerts,
        upcoming_earnings=company.expected_earnings_date,
        filing_history=filing_history,
        recent_transcripts=recent_transcripts,
        insider_activity=insider_activity,
        insider_sentiment=insider_sentiment,
    )


class TranscriptTurnItem(BaseModel):
    speaker_name: Optional[str]
    speaker_title: Optional[str]
    section_name: str
    text: str


class TranscriptDetailResponse(BaseModel):
    id: str
    ticker: str
    company_name: Optional[str]
    earnings_date: Optional[datetime]
    fiscal_quarter: Optional[str]
    fiscal_year: Optional[int]
    call_type: str
    prepared_remarks: str
    qa_section: str
    turns: list[TranscriptTurnItem]


@router.get("/{ticker}/transcripts/{transcript_id}", response_model=TranscriptDetailResponse)
async def transcript_detail(
    ticker: str,
    transcript_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TranscriptDetailResponse:
    _ = user
    ticker = ticker.upper()
    try:
        tid = UUID(transcript_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid transcript id",
        ) from exc

    transcript = await db.scalar(
        select(Transcript).where(
            Transcript.id == tid,
            Transcript.ticker == ticker,
        )
    )
    if not transcript:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transcript not found")

    chunks_result = await db.execute(
        select(Chunk)
        .where(Chunk.transcript_id == transcript.id)
        .order_by(Chunk.chunk_index)
    )
    turns = [
        TranscriptTurnItem(
            speaker_name=c.speaker_name,
            speaker_title=c.speaker_title,
            section_name=c.section_name or "prepared_remarks",
            text=c.raw_text or "",
        )
        for c in chunks_result.scalars().all()
    ]

    return TranscriptDetailResponse(
        id=str(transcript.id),
        ticker=transcript.ticker,
        company_name=transcript.company_name,
        earnings_date=transcript.earnings_date,
        fiscal_quarter=transcript.fiscal_quarter,
        fiscal_year=transcript.fiscal_year,
        call_type=transcript.call_type,
        prepared_remarks=transcript.prepared_remarks or "",
        qa_section=transcript.qa_section or "",
        turns=turns,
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
