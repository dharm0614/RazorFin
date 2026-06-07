"""Company profile and pre-earnings brief API routes."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

import anthropic
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.api.alert_routes import ReceiptItem
from backend.app.filing_activity import latest_filing_activity, recent_filing_activity_rows
from backend.app.filing_diff import word_level_diff
from backend.app.rag.receipts import build_receipts, build_receipts_from_chunks
from backend.app.since_added import since_added_alerts
from backend.app.decision_support import generate_decision_support, get_cached_analysis
from backend.app.models import (
    Alert,
    Chunk,
    Company,
    EarningsAftermath,
    EarningsBrief,
    Filing,
    InsiderTransaction,
    Note,
    Transcript,
    User,
    Watchlist,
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


class FilingActivityItem(BaseModel):
    filing_id: str
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    material_changes_detected: bool
    unread_changes: bool
    alert_id: Optional[str]


class FilingDetailResponse(BaseModel):
    filing_id: str
    ticker: str
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    filing_text: str
    receipts: list[ReceiptItem]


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
    shares_amount: Optional[float] = None
    price_per_share: Optional[float] = None
    transaction_date: Optional[datetime]
    significance: Optional[str]
    summary: Optional[str]
    is_plan: bool = False


class InsiderSummary90d(BaseModel):
    bought_shares: float
    bought_value: float
    sold_shares: float
    sold_value: float


class SinceAddedItem(BaseModel):
    alert_id: str
    filing_id: Optional[str]
    filing_type: Optional[str]
    filed_at: Optional[datetime]
    summary: Optional[str]
    has_note: bool = False
    note_text: Optional[str] = None


class SinceAddedSection(BaseModel):
    date_added: datetime
    items: list[SinceAddedItem]


class DecisionSupportSignal(BaseModel):
    signal: str
    source_filing_id: str
    filing_type: str
    date: str


class InsiderActivityAnalysis(BaseModel):
    summary: str
    net_sentiment: str
    transactions: list[dict]


class DecisionSupportAnalysis(BaseModel):
    going_well: list[DecisionSupportSignal]
    watch_for: list[DecisionSupportSignal]
    insider_activity: InsiderActivityAnalysis


class DecisionSupportResponse(BaseModel):
    ticker: str
    analysis: DecisionSupportAnalysis
    generated_at: datetime
    cached: bool


class EarningsAftermathItem(BaseModel):
    what_was_guided: Optional[str] = None
    what_happened: Optional[str] = None
    change: Optional[str] = None
    significance: Optional[str] = None
    section: Optional[str] = None
    source_filing_id: str
    verdict: Optional[str] = None


class EarningsAftermathSection(BaseModel):
    promises_vs_reality: list[EarningsAftermathItem]
    tone_changes: list[EarningsAftermathItem]
    filing_changes_after_call: list[EarningsAftermathItem]
    generated_at: datetime
    transcript_id: str


class CompanyProfileResponse(BaseModel):
    ticker: str
    company_name: Optional[str]
    cik_number: Optional[str]
    build_status: str
    data_status: str
    last_filing_date: Optional[datetime]
    last_filing_type: Optional[str]
    material_changes_detected: bool
    unread_changes: bool
    latest_filing_alert_id: Optional[str]
    latest_filing_id: Optional[str]
    recent_filing_activity: list[FilingActivityItem]
    recent_alerts: list[RecentAlertItem]
    upcoming_earnings: Optional[datetime]
    filing_history: list[FilingHistoryItem]
    recent_transcripts: list[RecentTranscriptItem]
    insider_activity: list[InsiderActivityItem]
    insider_sentiment: Optional[str]
    insider_timeline: list[InsiderActivityItem]
    insider_summary_90d: InsiderSummary90d
    since_you_added: Optional[SinceAddedSection] = None
    is_foreign_filer: bool = False
    earnings_days_until: Optional[int] = None
    is_on_watchlist: bool = False
    earnings_aftermath: Optional[EarningsAftermathSection] = None
    decision_support_cached_at: Optional[datetime] = None
    decision_support: Optional[DecisionSupportAnalysis] = None


def _analysis_from_raw(raw: dict[str, Any]) -> DecisionSupportAnalysis:
    """Build API model from cached JSON; tolerate partial Claude payloads."""
    def signals(key: str) -> list[DecisionSupportSignal]:
        out: list[DecisionSupportSignal] = []
        for item in raw.get(key) or []:
            if not isinstance(item, dict):
                continue
            try:
                out.append(DecisionSupportSignal(**item))
            except Exception:
                continue
        return out

    insider_raw = raw.get("insider_activity") or {}
    if not isinstance(insider_raw, dict):
        insider_raw = {}
    try:
        insider = InsiderActivityAnalysis(**insider_raw)
    except Exception:
        insider = InsiderActivityAnalysis(
            summary=str(insider_raw.get("summary") or ""),
            net_sentiment=str(insider_raw.get("net_sentiment") or "neutral"),
            transactions=insider_raw.get("transactions") or [],
        )

    return DecisionSupportAnalysis(
        going_well=signals("going_well"),
        watch_for=signals("watch_for"),
        insider_activity=insider,
    )


class EarningsBriefSection(BaseModel):
    title: str
    content: str
    receipts: list[ReceiptItem] = []


class EarningsBriefResponse(BaseModel):
    ticker: str
    generated_at: datetime
    earnings_date: Optional[datetime] = None
    cached: bool
    sections: list[EarningsBriefSection]
    what_changed: EarningsBriefSection
    questions_to_answer: EarningsBriefSection
    key_metrics: EarningsBriefSection


class CompanySearchResult(BaseModel):
    ticker: str
    company_name: Optional[str]


def _search_rank(query: str, company: Company) -> tuple[int, str]:
    q_upper = query.upper()
    q_lower = query.lower()
    ticker = (company.ticker or "").upper()
    name = (company.company_name or "").lower()

    if ticker == q_upper:
        return (0, ticker)
    if ticker.startswith(q_upper):
        return (1, ticker)
    if name.startswith(q_lower):
        return (2, ticker)
    if q_lower in name:
        return (3, ticker)
    return (4, ticker)


@router.get("/search", response_model=list[CompanySearchResult])
async def search_companies(
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    q: str = Query("", max_length=100),
) -> list[CompanySearchResult]:
    _ = user
    query = q.strip()
    if not query:
        return []

    q_upper = query.upper()
    q_lower = query.lower()
    ticker_prefix = f"{q_upper}%"
    name_contains = f"%{q_lower}%"

    result = await db.execute(
        select(Company)
        .where(
            or_(
                func.upper(Company.ticker) == q_upper,
                Company.ticker.ilike(ticker_prefix),
                Company.ticker.ilike(f"%{q_upper}%"),
                Company.company_name.ilike(name_contains),
            )
        )
        .limit(250)
    )
    companies = list(result.scalars().all())
    companies.sort(key=lambda c: _search_rank(query, c))

    results = [
        CompanySearchResult(ticker=c.ticker, company_name=c.company_name)
        for c in companies[:20]
    ]

    if results:
        from backend.services.company_enrichment import (
            check_has_enrichment_data,
            schedule_enrichment_if_missing,
        )

        top_ticker = results[0].ticker
        if not await check_has_enrichment_data(db, top_ticker):
            background_tasks.add_task(schedule_enrichment_if_missing, top_ticker)

    return results


def _brief_cache_key(ticker: str) -> str:
    return f"earnings_brief:{ticker.upper()}"


async def _transcript_brief_receipts(
    db: AsyncSession, transcript: Optional[Transcript], limit: int = 4
) -> list[dict[str, Any]]:
    """Receipts for prepared remarks / guidance sections on the pre-earnings brief."""
    if transcript is None:
        return []

    result = await db.execute(
        select(Chunk)
        .where(Chunk.transcript_id == transcript.id)
        .order_by(Chunk.chunk_index)
        .limit(limit)
    )
    rows = list(result.scalars().all())
    if rows:
        return await build_receipts_from_chunks([c.id for c in rows], rows, db)

    prepared = (transcript.prepared_remarks or "").strip()
    if not prepared:
        return []

    excerpt = prepared[:4000]
    return [
        {
            "chunk_id": str(transcript.id),
            "filing_id": None,
            "transcript_id": str(transcript.id),
            "ticker": (transcript.ticker or "").upper(),
            "source_type": "transcript",
            "section_name": "Prepared Remarks",
            "page_number": 1,
            "chunk_raw_text": excerpt,
            "sentence_text": excerpt[:280],
            "sentence_char_start": 0,
            "sentence_char_end": min(280, len(excerpt)),
        }
    ]


async def _generate_earnings_brief(ticker: str, db: AsyncSession) -> dict[str, Any]:
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    earnings_date = (company.next_earnings_date or company.expected_earnings_date) if company else None

    transcripts_result = await db.execute(
        select(Transcript)
        .where(Transcript.ticker == ticker)
        .order_by(desc(Transcript.earnings_date).nulls_last())
        .limit(4)
    )
    transcripts = list(transcripts_result.scalars().all())
    latest_transcript = transcripts[0] if transcripts else None
    guidance_receipts = await _transcript_brief_receipts(db, latest_transcript)

    latest_10q = await db.scalar(
        select(Filing)
        .where(
            Filing.ticker == ticker,
            Filing.filing_type.ilike("%10-Q%"),
            Filing.processing_status == "complete",
        )
        .order_by(desc(Filing.filed_at).nulls_last())
        .limit(1)
    )

    risk_text = ""
    risk_receipts: list[dict[str, Any]] = []
    if latest_10q:
        risk_chunks = await db.execute(
            select(Chunk)
            .where(
                Chunk.filing_id == latest_10q.id,
                Chunk.section_name.ilike("%risk%"),
            )
            .order_by(Chunk.chunk_index)
            .limit(6)
        )
        risk_rows = list(risk_chunks.scalars().all())
        risk_text = "\n".join((c.raw_text or "")[:2000] for c in risk_rows)
        if risk_rows:
            filing_text = risk_text
            built = await build_receipts(
                [c.id for c in risk_rows[:3]], risk_rows, filing_text, db=db
            )
            risk_receipts = built

    since_30d = datetime.now(timezone.utc) - timedelta(days=30)
    insider_result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= since_30d,
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(20)
    )
    insiders = list(insider_result.scalars().all())
    insider_lines = [
        f"{r.filer_name} ({r.filer_title or '—'}): "
        f"{'Buy' if (r.transaction_type or '').upper() == 'P' else 'Sell'} "
        f"{r.shares_amount or 0} shares @ ${r.price_per_share or 0} "
        f"= ${r.total_value or 0} on {r.transaction_date}"
        for r in insiders
    ]

    alerts_result = await db.execute(
        select(Alert)
        .where(
            Alert.ticker == ticker,
            Alert.material_changes_detected.is_(True),
        )
        .order_by(desc(Alert.delivered_at).nulls_last())
        .limit(5)
    )
    recent_changes = list(alerts_result.scalars().all())

    context_parts = [
        f"Prepare a pre-earnings brief for {ticker}.",
        f"Upcoming earnings date: {earnings_date or 'unknown'}.",
        "",
        "LAST 4 QUARTERS EARNINGS TRANSCRIPT EXCERPTS:",
    ]
    for t in transcripts:
        excerpt = (t.prepared_remarks or t.qa_section or "")[:3000]
        context_parts.append(
            f"\n[{t.fiscal_quarter or '?'} {t.fiscal_year or ''} | {t.earnings_date}]\n{excerpt}"
        )

    context_parts.extend(["", "MOST RECENT 10-Q RISK FACTORS:", risk_text[:8000] or "None on file"])
    context_parts.extend(["", "INSIDER FORM 4 (LAST 30 DAYS):"])
    context_parts.extend(insider_lines or ["None on file"])
    context_parts.extend(["", "RECENT MATERIAL FILING CHANGES:"])
    for a in recent_changes:
        context_parts.append(f"- {a.change_summary or a.summary}")

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=2500,
        system=(
            "You are a forensic financial analyst preparing a pre-earnings brief. "
            "Respond with exactly five sections using these headers on their own lines:\n"
            "WHAT MANAGEMENT GUIDED LAST QUARTER:\n"
            "WHAT ACTUALLY HAPPENED VS PRIOR GUIDANCE:\n"
            "KEY RISK FACTORS TO WATCH:\n"
            "INSIDER ACTIVITY BEFORE EARNINGS:\n"
            "WHAT TO LISTEN FOR ON THE CALL:\n"
            "Be specific. Quote guidance language where possible. "
            "For 'What to listen for', give exactly 3 bullet points based on filing language changes."
        ),
        messages=[{"role": "user", "content": "\n".join(context_parts)}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")

    def _section(header: str, fallback: str) -> str:
        pattern = rf"{re.escape(header)}\s*(.*?)(?=\n[A-Z][A-Z\s]+:|$)"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else fallback

    section_defs = [
        ("What management guided last quarter", "WHAT MANAGEMENT GUIDED LAST QUARTER:", "Review the most recent earnings call for guidance language."),
        ("What actually happened vs prior guidance", "WHAT ACTUALLY HAPPENED VS PRIOR GUIDANCE:", "Compare prior guidance to the latest 10-Q results."),
        ("Key risk factors to watch", "KEY RISK FACTORS TO WATCH:", "Review risk factor expansions in the latest 10-Q."),
        ("Insider activity before earnings", "INSIDER ACTIVITY BEFORE EARNINGS:", "No significant insider activity in the last 30 days." if not insiders else "\n".join(insider_lines)),
        ("What to listen for on the call", "WHAT TO LISTEN FOR ON THE CALL:", "Monitor guidance updates, margin trends, and risk factor themes."),
    ]

    sections = []
    for title, header, fallback in section_defs:
        content = _section(header, fallback)
        title_lower = title.lower()
        if "risk" in title_lower:
            receipts = risk_receipts
        elif "guided" in title_lower or "happened" in title_lower or "listen" in title_lower:
            receipts = guidance_receipts
        else:
            receipts = []
        sections.append({"title": title, "content": content, "receipts": receipts})

    generated_at = datetime.now(timezone.utc).isoformat()
    return {
        "ticker": ticker,
        "generated_at": generated_at,
        "earnings_date": earnings_date.isoformat() if earnings_date else None,
        "cached": False,
        "sections": sections,
        "what_changed": sections[0],
        "questions_to_answer": sections[4],
        "key_metrics": sections[1],
    }


def _brief_from_stored(data: dict[str, Any], cached: bool) -> EarningsBriefResponse:
    sections_raw = data.get("sections") or []
    sections = [
        EarningsBriefSection(
            title=s["title"],
            content=s["content"],
            receipts=[ReceiptItem(**r) for r in s.get("receipts", [])],
        )
        for s in sections_raw
    ]
    if not sections:
        sections = [
            EarningsBriefSection(**data["what_changed"]),
            EarningsBriefSection(**data["questions_to_answer"]),
            EarningsBriefSection(**data["key_metrics"]),
        ]
    earnings_raw = data.get("earnings_date")
    earnings_dt = datetime.fromisoformat(earnings_raw) if earnings_raw else None
    return EarningsBriefResponse(
        ticker=data["ticker"],
        generated_at=datetime.fromisoformat(data["generated_at"]),
        earnings_date=earnings_dt,
        cached=cached,
        sections=sections,
        what_changed=sections[0] if sections else EarningsBriefSection(title="", content=""),
        questions_to_answer=sections[4] if len(sections) > 4 else EarningsBriefSection(title="", content=""),
        key_metrics=sections[1] if len(sections) > 1 else EarningsBriefSection(title="", content=""),
    )


async def _load_db_brief(db: AsyncSession, ticker: str, earnings_date: Optional[datetime]) -> Optional[dict[str, Any]]:
    query = select(EarningsBrief).where(EarningsBrief.ticker == ticker)
    if earnings_date:
        query = query.where(EarningsBrief.earnings_date == earnings_date)
    query = query.order_by(desc(EarningsBrief.generated_at)).limit(1)
    row = await db.scalar(query)
    if row and row.brief_content:
        return row.brief_content
    return None


async def _save_db_brief(
    db: AsyncSession,
    ticker: str,
    brief: dict[str, Any],
    earnings_date: Optional[datetime],
) -> None:
    row = EarningsBrief(
        ticker=ticker,
        brief_content=brief,
        generated_at=datetime.fromisoformat(brief["generated_at"]),
        earnings_date=earnings_date,
    )
    db.add(row)
    await db.flush()


@router.get("/{ticker}/profile", response_model=CompanyProfileResponse)
async def company_profile(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CompanyProfileResponse:
    ticker = ticker.upper()
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {ticker} not found",
        )

    activity = await latest_filing_activity(db, ticker, user.id)
    activity_rows = await recent_filing_activity_rows(db, ticker, user.id, limit=3)
    recent_filing_activity = [
        FilingActivityItem(
            filing_id=row.filing_id,
            filing_type=row.filing_type,
            filed_at=row.filed_at,
            material_changes_detected=row.material_changes_detected,
            unread_changes=row.unread_changes,
            alert_id=row.alert_id,
        )
        for row in activity_rows
    ]

    alerts_result = await db.execute(
        select(Alert)
        .where(Alert.ticker == ticker, Alert.user_id == user.id)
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
    buy_shares = sum(
        r.shares_amount or 0 for r in rows_90 if (r.transaction_type or "").upper() == "P"
    )
    sell_shares = sum(
        r.shares_amount or 0 for r in rows_90 if (r.transaction_type or "").upper() == "S"
    )
    insider_sentiment = "bullish" if buy_vol >= sell_vol else "bearish"
    insider_summary_90d = InsiderSummary90d(
        bought_shares=float(buy_shares),
        bought_value=float(buy_vol),
        sold_shares=float(sell_shares),
        sold_value=float(sell_vol),
    )

    def _map_insider(row: InsiderTransaction) -> InsiderActivityItem:
        ttype = (row.transaction_type or "").upper()
        summary_lower = (row.summary or "").lower()
        is_plan = "10b5" in summary_lower or (row.ownership_type or "").lower().find("10b5") >= 0
        return InsiderActivityItem(
            id=str(row.id),
            filer_name=row.filer_name,
            filer_title=row.filer_title,
            transaction_type="Buy" if ttype == "P" else "Sell",
            total_value=row.total_value,
            shares_amount=row.shares_amount,
            price_per_share=row.price_per_share,
            transaction_date=row.transaction_date,
            significance=row.significance,
            summary=row.summary,
            is_plan=is_plan,
        )

    insider_result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.significance.in_(("high", "medium")),
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(5)
    )
    insider_activity = [_map_insider(row) for row in insider_result.scalars().all()]

    since_12m = datetime.now(timezone.utc) - timedelta(days=365)
    timeline_result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= since_12m,
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(60)
    )
    insider_timeline = [_map_insider(row) for row in timeline_result.scalars().all()]

    date_added, since_rows = await since_added_alerts(db, user.id, ticker)
    note_rows = await db.execute(
        select(Note).where(
            Note.user_id == user.id,
            func.upper(Note.ticker) == ticker,
            Note.alert_id.isnot(None),
        )
    )
    notes_by_alert = {str(n.alert_id): n for n in note_rows.scalars().all()}
    since_items: list[SinceAddedItem] = []
    for row in since_rows:
        note = notes_by_alert.get(row["alert_id"])
        since_items.append(
            SinceAddedItem(
                **row,
                has_note=note is not None,
                note_text=note.note_text if note else None,
            )
        )
    since_you_added = (
        SinceAddedSection(date_added=date_added, items=since_items)
        if since_items
        else None
    )

    on_watchlist = await db.scalar(
        select(Watchlist.id).where(
            Watchlist.user_id == user.id,
            func.upper(Watchlist.ticker) == ticker,
        )
    )

    earnings_aftermath: Optional[EarningsAftermathSection] = None
    latest_transcript = await db.scalar(
        select(Transcript)
        .where(Transcript.ticker == ticker, Transcript.processing_status == "complete")
        .order_by(desc(Transcript.earnings_date).nulls_last())
        .limit(1)
    )
    if latest_transcript:
        aftermath_row = await db.scalar(
            select(EarningsAftermath).where(
                EarningsAftermath.transcript_id == latest_transcript.id
            )
        )
        if aftermath_row and aftermath_row.analysis_json:
            data = aftermath_row.analysis_json
            earnings_aftermath = EarningsAftermathSection(
                promises_vs_reality=[
                    EarningsAftermathItem(**item)
                    for item in data.get("promises_vs_reality", [])
                ],
                tone_changes=[
                    EarningsAftermathItem(**item) for item in data.get("tone_changes", [])
                ],
                filing_changes_after_call=[
                    EarningsAftermathItem(**item)
                    for item in data.get("filing_changes_after_call", [])
                ],
                generated_at=aftermath_row.generated_at,
                transcript_id=str(latest_transcript.id),
            )

    cached_support = await get_cached_analysis(db, user.id, ticker, include_shared=True)
    decision_support_cached_at = cached_support[1] if cached_support else None
    decision_support_payload: Optional[DecisionSupportAnalysis] = None
    if cached_support:
        try:
            decision_support_payload = _analysis_from_raw(cached_support[0])
        except Exception:
            decision_support_payload = None
            decision_support_cached_at = None

    foreign_check = await db.scalar(
        select(func.count())
        .select_from(Filing)
        .where(
            Filing.ticker == ticker,
            Filing.filing_type.in_(("20-F", "6-K")),
        )
    )
    is_foreign = bool(getattr(company, "is_foreign_filer", False)) or int(foreign_check or 0) > 0

    earnings_dt = company.next_earnings_date or company.expected_earnings_date
    earnings_days: Optional[int] = None
    if earnings_dt:
        ed = earnings_dt if earnings_dt.tzinfo else earnings_dt.replace(tzinfo=timezone.utc)
        earnings_days = max(0, (ed - datetime.now(timezone.utc)).days)

    return CompanyProfileResponse(
        ticker=company.ticker,
        company_name=company.company_name,
        cik_number=company.cik_number,
        build_status=company.build_status,
        data_status=company.data_status,
        last_filing_date=activity.last_filing_date,
        last_filing_type=activity.last_filing_type,
        material_changes_detected=activity.material_changes_detected,
        unread_changes=activity.unread_changes,
        latest_filing_alert_id=activity.latest_filing_alert_id,
        latest_filing_id=activity.latest_filing_id,
        recent_filing_activity=recent_filing_activity,
        recent_alerts=recent_alerts,
        upcoming_earnings=earnings_dt,
        filing_history=filing_history,
        recent_transcripts=recent_transcripts,
        insider_activity=insider_activity,
        insider_sentiment=insider_sentiment,
        insider_timeline=insider_timeline,
        insider_summary_90d=insider_summary_90d,
        since_you_added=since_you_added,
        is_foreign_filer=is_foreign,
        earnings_days_until=earnings_days,
        is_on_watchlist=on_watchlist is not None,
        earnings_aftermath=earnings_aftermath,
        decision_support_cached_at=decision_support_cached_at,
        decision_support=decision_support_payload,
    )


@router.get("/{ticker}/decision-support", response_model=DecisionSupportResponse)
async def get_decision_support(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DecisionSupportResponse:
    """Return cached analysis only — fast path for mobile (no Claude call)."""
    ticker = ticker.upper()
    cached = await get_cached_analysis(db, user.id, ticker, include_shared=True)
    if not cached:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis not ready yet",
        )
    analysis_raw, generated_at = cached
    return DecisionSupportResponse(
        ticker=ticker,
        analysis=_analysis_from_raw(analysis_raw),
        generated_at=generated_at,
        cached=True,
    )


@router.post("/{ticker}/decision-support", response_model=DecisionSupportResponse)
async def decision_support(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DecisionSupportResponse:
    ticker = ticker.upper()
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Company {ticker} not found")

    try:
        analysis_raw, generated_at, cached = await generate_decision_support(
            db, user.id, ticker
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Decision support analysis failed") from exc

    return DecisionSupportResponse(
        ticker=ticker,
        analysis=_analysis_from_raw(analysis_raw),
        generated_at=generated_at,
        cached=cached,
    )


@router.get("/{ticker}/filings/{filing_id}", response_model=FilingDetailResponse)
async def filing_detail(
    ticker: str,
    filing_id: str,
    highlight: Optional[str] = Query(None, max_length=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FilingDetailResponse:
    _ = user
    try:
        filing_uuid = UUID(filing_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filing id",
        ) from exc

    from backend.app.filing_content import filing_content_payload, load_filing_chunks

    filing, db_chunks, _fallback = await load_filing_chunks(db, filing_uuid)
    if filing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Filing not found",
        )

    try:
        payload = await filing_content_payload(db, filing_uuid, highlight=highlight)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Filing not found",
        ) from exc

    filing_text = payload["filing_text"]
    if not filing_text and not payload["chunks"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No filing content available",
        )

    receipts: list[ReceiptItem] = []
    if db_chunks:
        chunk_ids = [c.id for c in db_chunks[:8]]
        if highlight:
            needle = highlight.strip().lower()
            for c in db_chunks:
                section = (c.section_name or "").lower().replace("_", " ")
                if needle and (
                    needle[:30] in section
                    or needle[:40] in (c.raw_text or "").lower()
                ):
                    chunk_ids = [c.id]
                    break
        built = await build_receipts(chunk_ids, db_chunks, filing_text, db=db)
        receipts = [ReceiptItem(**r) for r in built]

    return FilingDetailResponse(
        filing_id=str(filing.id),
        ticker=filing.ticker,
        filing_type=filing.filing_type,
        filed_at=filing.filed_at,
        filing_text=filing_text,
        receipts=receipts,
    )


def _transcript_section_key(section_name: Optional[str]) -> str:
    """Normalize DB chunk section labels for the mobile transcript tabs."""
    if not section_name:
        return "prepared_remarks"
    n = section_name.lower().replace(" ", "_")
    if n in ("qa", "q_a", "qa_section", "q_and_a", "questions_and_answers"):
        return "qa_section"
    if n.startswith("qa") or "q&a" in section_name.lower():
        return "qa_section"
    if "prepared" in n or "remark" in n:
        return "prepared_remarks"
    return section_name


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
            section_name=_transcript_section_key(c.section_name),
            text=(c.raw_text or "").strip(),
        )
        for c in chunks_result.scalars().all()
        if (c.raw_text or "").strip()
    ]

    if not turns:
        if (transcript.prepared_remarks or "").strip():
            turns.append(
                TranscriptTurnItem(
                    speaker_name=None,
                    speaker_title=None,
                    section_name="prepared_remarks",
                    text=transcript.prepared_remarks.strip(),
                )
            )
        if (transcript.qa_section or "").strip():
            turns.append(
                TranscriptTurnItem(
                    speaker_name=None,
                    speaker_title=None,
                    section_name="qa_section",
                    text=transcript.qa_section.strip(),
                )
            )
        raw = (transcript.raw_text or "").strip()
        if not turns and len(raw) > 80:
            turns.append(
                TranscriptTurnItem(
                    speaker_name=None,
                    speaker_title=None,
                    section_name="prepared_remarks",
                    text=raw,
                )
            )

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
    company = await db.scalar(select(Company).where(Company.ticker == ticker))
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Company {ticker} not found")

    earnings_date = company.next_earnings_date or company.expected_earnings_date
    if earnings_date and earnings_date.tzinfo is None:
        earnings_date = earnings_date.replace(tzinfo=timezone.utc)

    db_cached = await _load_db_brief(db, ticker, earnings_date)
    if db_cached:
        return _brief_from_stored(db_cached, cached=True)

    redis = get_redis()
    cache_key = _brief_cache_key(ticker)
    cached = await redis.get(cache_key)
    if cached:
        raw = cached.decode("utf-8") if isinstance(cached, bytes) else cached
        data = json.loads(raw)
        return _brief_from_stored(data, cached=True)

    brief = await _generate_earnings_brief(ticker, db)
    await redis.set(cache_key, json.dumps(brief), ex=EARNINGS_BRIEF_TTL_SECONDS)
    await _save_db_brief(db, ticker, brief, earnings_date)

    return _brief_from_stored(brief, cached=False)
