"""
Structural long-term health score from official SEC regulatory disclosures.

Designed to move slowly via per-component exponential weighted moving averages.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import AsyncSessionLocal
from backend.app.models import (
    Chunk,
    Company,
    Filing,
    HealthScore,
    InsiderTransaction,
    Transcript,
)

logger = logging.getLogger(__name__)

HEALTH_SCORE_DISCLAIMER = (
    "Health scores reflect signals from official SEC regulatory filings. "
    "This is not investment advice. Always consult a qualified financial adviser "
    "before making investment decisions."
)

MIN_FILINGS_FOR_SCORE = 2
INSUFFICIENT_DATA_SCORE = 65
INSUFFICIENT_DATA_LABEL = "Insufficient Data"
INSUFFICIENT_DATA_COLOR = "#eab308"
NEUTRAL_GUIDANCE_SCORE = 60.0
NEUTRAL_INSIDER_SCORE = 60.0

W_RISK = 0.30
W_AUDIT = 0.25
W_GUIDANCE = 0.20
W_INSIDER = 0.15
W_CASH = 0.10

EWMA_RISK = (0.30, 0.70)
EWMA_AUDIT = (0.20, 0.80)
EWMA_GUIDANCE = (0.25, 0.75)
EWMA_INSIDER = (0.35, 0.65)
EWMA_CASH = (0.25, 0.75)

QUARTERLY_FORMS = frozenset({"10-K", "10-Q"})

GOING_CONCERN_RE = re.compile(
    r"going\s+concern|substantial\s+doubt.*continue|ability\s+to\s+continue\s+as\s+a\s+going\s+concern",
    re.IGNORECASE,
)
MATERIAL_WEAKNESS_RE = re.compile(
    r"material\s+weakness(?:es)?(?!\s+(?:were\s+)?not|.*\bno\b)",
    re.IGNORECASE,
)
QUALIFIED_OPINION_RE = re.compile(
    r"qualified\s+opinion|except\s+for\s+the\s+effect|adverse\s+opinion|disclaimer\s+of\s+opinion",
    re.IGNORECASE,
)
UNQUALIFIED_CLEAN_RE = re.compile(
    r"unqualified\s+opinion|present\s+fairly|clean\s+opinion",
    re.IGNORECASE,
)
RISK_HEADING_RE = re.compile(
    r"(?:^|\n)\s*(?:Item\s+1A\.?\s*)?Risk\s+Factors",
    re.IGNORECASE,
)
OCF_RE = re.compile(
    r"net\s+cash\s+(?:provided\s+by|used\s+in)\s+operating\s+activities?"
    r"[^\d\-()]*([\(\)\-\$,\d]+)",
    re.IGNORECASE,
)
REVENUE_RE = re.compile(
    r"(?:total\s+)?(?:net\s+)?revenues?[^\d\-()]*([\(\)\-\$,\d]+)",
    re.IGNORECASE,
)
NET_INCOME_RE = re.compile(
    r"net\s+(?:income|loss|earnings)[^\d\-()]*([\(\)\-\$,\d]+)",
    re.IGNORECASE,
)
GUIDANCE_BEAT_RE = re.compile(
    r"\b(raised\s+guidance|raising\s+guidance|above\s+guidance|beat\s+guidance|exceeded\s+expectations)\b",
    re.IGNORECASE,
)
GUIDANCE_MISS_RE = re.compile(
    r"\b(lowered\s+guidance|below\s+guidance|missed\s+guidance|short\s+of\s+expectations)\b",
    re.IGNORECASE,
)
OFFICER_RE = re.compile(
    r"\b(officer|director|ceo|cfo|coo|president|chief\s+)\b",
    re.IGNORECASE,
)
CSUITE_RE = re.compile(r"chief\s+executive|(?:\bCEO\b)|chief\s+financial|(?:\bCFO\b)", re.IGNORECASE)
PLAN_SALE_RE = re.compile(r"10b5-1|10b5\s*-\s*1|rule\s+10b5|automatic\s+sale|option\s+exercise|stock\s+option|rsu|restricted\s+stock", re.IGNORECASE)

AUDIT_SECTIONS = frozenset(
    {
        "Report of Independent Registered Public Accounting Firm",
        "Controls and Procedures",
        "Financial Statements",
        "General",
    }
)
CASH_FLOW_SECTIONS = frozenset(
    {
        "Consolidated Statements of Cash Flows",
        "Cash Flows",
        "Financial Statements",
        "General",
    }
)


@dataclass
class HealthComputation:
    composite_score: int
    score_label: str
    score_color: str
    component_risk_factors: float
    component_audit: float
    component_guidance: float
    component_insider: float
    component_cash: float
    positive_signals: list[str] = field(default_factory=list)
    negative_signals: list[str] = field(default_factory=list)
    insufficient_data: bool = False


def _clamp(score: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, score))


def _ewma(new_reading: float, previous: Optional[float], alpha_new: float) -> float:
    if previous is None:
        return _clamp(new_reading)
    return _clamp(alpha_new * new_reading + (1.0 - alpha_new) * previous)


def get_health_score_label(score: float) -> str:
    if score >= 85:
        return "Strong"
    if score >= 70:
        return "Stable"
    if score >= 55:
        return "Watch"
    if score >= 40:
        return "Caution"
    return "Alert"


def get_health_score_color(score: float) -> str:
    if score >= 85:
        return "#22c55e"
    if score >= 70:
        return "#86efac"
    if score >= 55:
        return "#eab308"
    if score >= 40:
        return "#f97316"
    return "#ef4444"


def _top_signals(positive: list[str], negative: list[str], limit: int = 3) -> tuple[list[str], list[str]]:
    return positive[:limit], negative[:limit]


def _section_text(chunks: list[Chunk], section_names: set[str]) -> str:
    parts = [
        c.raw_text or ""
        for c in chunks
        if (c.section_name or "General") in section_names
    ]
    if not parts:
        return "\n".join(c.raw_text or "" for c in chunks)
    return "\n".join(parts)


def _all_text(chunks: list[Chunk]) -> str:
    return "\n".join(c.raw_text or "" for c in chunks)


def _risk_excerpt(text: str, limit: int = 20000) -> str:
    match = RISK_HEADING_RE.search(text)
    if match:
        return text[match.start() : match.start() + limit]
    idx = text.lower().find("risk factors")
    if idx >= 0:
        return text[idx : idx + limit]
    return ""


def _risk_categories(text: str) -> dict[str, str]:
    """Map category key -> body text from risk factors section."""
    excerpt = _risk_excerpt(text)
    if not excerpt:
        return {}

    lines = excerpt.splitlines()
    categories: dict[str, str] = {}
    current_key: Optional[str] = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal current_key, buffer
        if current_key and buffer:
            categories[current_key] = "\n".join(buffer).strip()
        buffer = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        is_header = (
            len(stripped) < 90
            and (
                stripped.isupper()
                or re.match(r"^[A-Z][A-Za-z0-9\s,&\-]{3,80}$", stripped)
                or re.match(r"^Risk\s+Factors", stripped, re.I)
            )
            and not stripped.endswith(".")
        )
        if is_header and len(stripped.split()) <= 12:
            flush()
            current_key = re.sub(r"\s+", " ", stripped.lower())[:120]
            buffer = []
        elif current_key:
            buffer.append(stripped)
    flush()

    if len(categories) < 2:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", excerpt) if len(p.strip()) > 80]
        categories = {}
        for idx, para in enumerate(paragraphs[:25]):
            categories[f"block_{idx}"] = para
    return categories


async def _fetch_chunks(session: AsyncSession, filing_id: UUID) -> list[Chunk]:
    result = await session.execute(
        select(Chunk).where(Chunk.filing_id == filing_id).order_by(Chunk.chunk_index)
    )
    return list(result.scalars().all())


async def _quarterly_filings(session: AsyncSession, ticker: str, *, limit: int = 8) -> list[Filing]:
    result = await session.execute(
        select(Filing)
        .where(
            Filing.ticker == ticker,
            Filing.processing_status == "complete",
            Filing.filing_type.in_(list(QUARTERLY_FORMS)),
        )
        .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
        .limit(limit)
    )
    rows = list(result.scalars().all())
    rows.reverse()
    return rows


async def _latest_transcripts(
    session: AsyncSession, ticker: str, *, limit: int = 8
) -> list[Transcript]:
    result = await session.execute(
        select(Transcript)
        .where(Transcript.ticker == ticker, Transcript.processing_status == "complete")
        .order_by(desc(Transcript.earnings_date).nulls_last(), desc(Transcript.id))
        .limit(limit)
    )
    return list(reversed(result.scalars().all()))


async def _insider_transactions(session: AsyncSession, ticker: str) -> list[InsiderTransaction]:
    since = datetime.now(timezone.utc) - timedelta(days=120)
    result = await session.execute(
        select(InsiderTransaction).where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= since,
        )
    )
    return list(result.scalars().all())


def _parse_money(raw: str) -> Optional[float]:
    if not raw:
        return None
    cleaned = raw.strip()
    negative = "(" in cleaned or cleaned.startswith("-")
    digits = re.sub(r"[^\d.]", "", cleaned.replace("(", "").replace(")", ""))
    if not digits:
        return None
    try:
        value = float(digits)
    except ValueError:
        return None
    if "billion" in raw.lower() or cleaned.endswith("B"):
        value *= 1_000_000_000
    elif "million" in raw.lower() or cleaned.endswith("M"):
        value *= 1_000_000
    return -value if negative else value


def _extract_ocf(text: str) -> Optional[float]:
    match = OCF_RE.search(text)
    if match:
        return _parse_money(match.group(1))
    return None


def _extract_revenue(text: str) -> Optional[float]:
    match = REVENUE_RE.search(text)
    if match:
        return _parse_money(match.group(1))
    return None


def _is_open_market_purchase(row: InsiderTransaction) -> bool:
    if (row.transaction_type or "").upper() != "P":
        return False
    blob = f"{row.filer_title or ''} {row.filer_name or ''} {row.summary or ''}".lower()
    if PLAN_SALE_RE.search(blob):
        return False
    if "gift" in blob or "award" in blob or "grant" in blob:
        return False
    return bool(OFFICER_RE.search(blob))


def _is_voluntary_sale(row: InsiderTransaction) -> bool:
    if (row.transaction_type or "").upper() != "S":
        return False
    blob = f"{row.summary or ''} {row.filer_title or ''}".lower()
    if PLAN_SALE_RE.search(blob):
        return False
    return True


def _compute_risk_component(
    filings: list[Filing],
    chunks_by_filing: dict[UUID, list[Chunk]],
    prev_smoothed: Optional[float],
) -> tuple[float, list[str], list[str]]:
    positive: list[str] = []
    negative: list[str] = []

    risk_filings = [f for f in filings if (f.filing_type or "").upper() in QUARTERLY_FORMS][-4:]
    if len(risk_filings) < 2:
        raw = 70.0
        positive.append("Risk factor history limited — using neutral structural baseline")
        smoothed = _ewma(raw, prev_smoothed, EWMA_RISK[0])
        return smoothed, positive, negative

    cat_history: list[dict[str, str]] = []
    for filing in risk_filings:
        chunks = chunks_by_filing.get(filing.id, [])
        cat_history.append(_risk_categories(_all_text(chunks)))

    new_major = 0
    expanded = 0
    removed = 0

    for prev_cats, cur_cats in zip(cat_history, cat_history[1:]):
        prev_keys = set(prev_cats)
        cur_keys = set(cur_cats)
        new_keys = cur_keys - prev_keys
        gone_keys = prev_keys - cur_keys
        new_major += min(3, len(new_keys))
        removed += min(3, len(gone_keys))
        for key in prev_keys & cur_keys:
            prev_len = len(prev_cats.get(key, ""))
            cur_len = len(cur_cats.get(key, ""))
            if prev_len > 0 and cur_len > prev_len * 1.2:
                expanded += 1

    score = 70.0
    score -= min(24, new_major * 8)
    score -= min(16, expanded * 4)
    score += min(12, removed * 4)

    if new_major:
        negative.append(
            f"New major risk categories added across recent filings ({new_major})"
        )
    if expanded:
        negative.append(
            f"Existing risk factors expanded materially in recent filings ({expanded})"
        )
    if removed:
        positive.append(
            f"Risk factors removed or simplified in recent filings ({removed})"
        )
    if not negative and len(risk_filings) >= 3:
        positive.append("Risk factors stable across last 4 filings")
    if not positive and not negative:
        positive.append("Risk factor changes within normal range")

    raw = _clamp(score)
    smoothed = _ewma(raw, prev_smoothed, EWMA_RISK[0])
    return smoothed, positive, negative


def _audit_instant_reading(chunks: list[Chunk]) -> tuple[int, bool, str]:
    audit_text = _section_text(chunks, AUDIT_SECTIONS)
    full = _all_text(chunks)

    if GOING_CONCERN_RE.search(audit_text) or GOING_CONCERN_RE.search(full):
        return 20, False, "going_concern"
    if QUALIFIED_OPINION_RE.search(audit_text):
        return 45, False, "qualified"
    if MATERIAL_WEAKNESS_RE.search(audit_text) or MATERIAL_WEAKNESS_RE.search(
        _section_text(chunks, {"Controls and Procedures", "General"})
    ):
        return 55, False, "material_weakness"
    if UNQUALIFIED_CLEAN_RE.search(audit_text) or not MATERIAL_WEAKNESS_RE.search(full):
        return 85, True, "clean"
    return 85, True, "clean"


def _audit_sticky_reading(
    instant: int,
    condition: str,
    filing_clean: bool,
    prev_smoothed: Optional[float],
) -> float:
    if prev_smoothed is None:
        return float(instant)

    prev = prev_smoothed
    if instant < prev:
        return float(instant)

    if not filing_clean:
        return prev

    if condition == "going_concern":
        return min(85.0, prev + 8.0)
    if condition in ("material_weakness", "qualified"):
        return min(85.0, prev + 5.0)
    if prev < 85.0:
        return min(85.0, prev + 5.0)
    return prev


def _compute_audit_component(
    current_chunks: list[Chunk],
    prev_smoothed: Optional[float],
) -> tuple[float, list[str], list[str]]:
    positive: list[str] = []
    negative: list[str] = []

    instant, filing_clean, condition = _audit_instant_reading(current_chunks)
    sticky = _audit_sticky_reading(instant, condition, filing_clean, prev_smoothed)
    smoothed = _ewma(sticky, prev_smoothed, EWMA_AUDIT[0])

    if condition == "going_concern":
        negative.append("Going concern language present in recent filing")
    elif condition == "material_weakness":
        negative.append("Material weakness disclosed in internal controls")
    elif condition == "qualified":
        negative.append("Qualified audit opinion noted in recent filing")
    else:
        positive.append("Clean audit opinion maintained")

    if prev_smoothed is not None and prev_smoothed <= 25 and filing_clean:
        positive.append("Going concern language no longer present — gradual recovery underway")
    elif prev_smoothed is not None and prev_smoothed < 70 and filing_clean:
        positive.append("Audit signals improving across recent clean filings")

    return smoothed, positive, negative


def _guidance_quarter_points(
    transcript: Optional[Transcript],
    subsequent_filing_text: str,
) -> Optional[float]:
    if not transcript:
        return None

    guidance_text = f"{transcript.prepared_remarks or ''}\n{transcript.qa_section or ''}"
    has_guidance = bool(GUIDANCE_BEAT_RE.search(guidance_text) or GUIDANCE_MISS_RE.search(guidance_text))
    if not has_guidance and len(guidance_text) < 400:
        return 0.0

    rev_now = _extract_revenue(subsequent_filing_text)
    rev_hint_prior = None
    if rev_now is not None:
        rev_hint_prior = rev_now

    if GUIDANCE_MISS_RE.search(guidance_text):
        if rev_now is not None and rev_hint_prior is not None:
            return -8.0
        return -4.0

    if GUIDANCE_BEAT_RE.search(guidance_text):
        return 8.0

    income_match = NET_INCOME_RE.search(subsequent_filing_text)
    if income_match:
        income = _parse_money(income_match.group(1))
        if income is not None and income > 0:
            return 4.0

    return 0.0


def _compute_guidance_component(
    transcripts: list[Transcript],
    filings: list[Filing],
    chunks_by_filing: dict[UUID, list[Chunk]],
    prev_smoothed: Optional[float],
) -> tuple[float, list[str], list[str], bool]:
    positive: list[str] = []
    negative: list[str] = []
    had_data = False

    if len(transcripts) < 1 or len(filings) < 2:
        raw = NEUTRAL_GUIDANCE_SCORE
        smoothed = _ewma(raw, prev_smoothed, EWMA_GUIDANCE[0])
        return smoothed, positive, negative, False

    quarter_points: list[float] = []
    filing_texts = [
        _all_text(chunks_by_filing.get(f.id, [])) for f in filings
    ]

    for idx, transcript in enumerate(transcripts[-8:]):
        filing_idx = min(len(filing_texts) - 1, idx + 1)
        if filing_idx < 0:
            continue
        subsequent = filing_texts[filing_idx]
        pts = _guidance_quarter_points(transcript, subsequent)
        if pts is not None:
            had_data = True
            quarter_points.append(pts)

    if not had_data or not quarter_points:
        raw = NEUTRAL_GUIDANCE_SCORE
        smoothed = _ewma(raw, prev_smoothed, EWMA_GUIDANCE[0])
        return smoothed, positive, negative, False

    avg_pts = sum(quarter_points) / len(quarter_points)
    raw = _clamp(60.0 + avg_pts * 3.0)

    beats = sum(1 for p in quarter_points if p >= 4)
    misses = sum(1 for p in quarter_points if p <= -4)
    if beats >= max(2, len(quarter_points) // 2):
        positive.append("Management guidance consistently met or exceeded")
    if misses >= 2:
        negative.append("Management guidance missed in multiple recent quarters")
    if not positive and not negative:
        positive.append("Management guidance mixed but within neutral range")

    smoothed = _ewma(raw, prev_smoothed, EWMA_GUIDANCE[0])
    return smoothed, positive, negative, True


def _compute_insider_component(
    rows: list[InsiderTransaction],
    prev_smoothed: Optional[float],
) -> tuple[float, list[str], list[str]]:
    positive: list[str] = []
    negative: list[str] = []

    purchases = [r for r in rows if _is_open_market_purchase(r)]
    sales = [r for r in rows if _is_voluntary_sale(r)]

    now = datetime.now(timezone.utc)
    window_90 = now - timedelta(days=90)

    recent_purchases = [
        r
        for r in purchases
        if r.transaction_date and r.transaction_date >= window_90
    ]

    def cluster_in_30_day_window(events: list[InsiderTransaction]) -> bool:
        dates = sorted(e.transaction_date for e in events if e.transaction_date)
        if len(dates) < 3:
            return False
        for i in range(len(dates)):
            window_end = dates[i] + timedelta(days=30)
            count = sum(1 for d in dates if dates[i] <= d <= window_end)
            insiders = {
                e.filer_name
                for e in events
                if e.transaction_date and dates[i] <= e.transaction_date <= window_end
            }
            if count >= 3 and len(insiders) >= 3:
                return True
        return False

    raw = NEUTRAL_INSIDER_SCORE

    if cluster_in_30_day_window(purchases):
        raw = 90.0
        positive.append("Cluster insider open-market buying in last 90 days")
    elif recent_purchases:
        c_suite = [
            r
            for r in recent_purchases
            if CSUITE_RE.search(r.filer_title or "") or CSUITE_RE.search(r.filer_name or "")
        ]
        if c_suite:
            raw = 75.0
            positive.append("CEO or CFO open-market purchase in last 90 days")
        else:
            raw = 65.0
            positive.append("Officer open-market purchase in last 90 days")
    else:
        positive.append("No significant insider open-market buying — neutral signal")

    sell_window_start = now - timedelta(days=30)
    recent_sales = [
        r for r in sales if r.transaction_date and r.transaction_date >= sell_window_start
    ]
    sell_value = sum(r.total_value or 0 for r in recent_sales)
    sell_insiders = {r.filer_name for r in recent_sales if r.filer_name}
    if sell_value >= 10_000_000 and len(sell_insiders) >= 2:
        raw = min(raw, 40.0)
        negative.append(
            "Large coordinated insider selling in recent 30-day window"
        )

    smoothed = _ewma(raw, prev_smoothed, EWMA_INSIDER[0])
    return smoothed, positive, negative


def _compute_cash_component(
    filings: list[Filing],
    chunks_by_filing: dict[UUID, list[Chunk]],
    prev_smoothed: Optional[float],
) -> tuple[float, list[str], list[str]]:
    positive: list[str] = []
    negative: list[str] = []

    quarterly = [f for f in filings if (f.filing_type or "").upper() in QUARTERLY_FORMS][-4:]
    ocf_values: list[Optional[float]] = []
    for filing in quarterly:
        text = _section_text(chunks_by_filing.get(filing.id, []), CASH_FLOW_SECTIONS)
        if not text:
            text = _all_text(chunks_by_filing.get(filing.id, []))
        ocf_values.append(_extract_ocf(text))

    known = [v for v in ocf_values if v is not None]
    if len(known) < 2:
        raw = 60.0
        positive.append("Operating cash flow history limited — neutral contribution")
        smoothed = _ewma(raw, prev_smoothed, EWMA_CASH[0])
        return smoothed, positive, negative

    recent = known[-1]
    prior = known[-2]
    all_positive = all(v > 0 for v in known)
    all_negative = all(v < 0 for v in known)
    growing = all_positive and all(v >= prior for v, prior in zip(known[1:], known))
    declining = recent < prior
    worsening = len(known) >= 3 and known[-1] < known[-2] < known[-3]

    if all_positive and growing:
        raw = 85.0
        positive.append("Operating cash flow positive and growing across trailing quarters")
    elif all_positive and not declining:
        raw = 70.0
        positive.append("Operating cash flow positive with stable trend")
    elif all_positive and declining:
        raw = 60.0
        negative.append("Operating cash flow positive but trending lower")
    elif recent < 0 and not declining:
        raw = 50.0
        negative.append("Recent quarter negative operating cash flow with mixed trend")
    elif all_negative and worsening:
        raw = 20.0
        negative.append("Operating cash flow negative and worsening across quarters")
    elif all_negative or (recent < 0 and declining):
        raw = 35.0
        negative.append("Operating cash flow declining across multiple quarters")
    else:
        raw = 60.0

    if declining and len(known) >= 3 and not all_negative:
        negative.append("Operating cash flow declined in recent sequential quarters")

    smoothed = _ewma(raw, prev_smoothed, EWMA_CASH[0])
    return smoothed, positive, negative


def _composite_from_components(
    risk: float,
    audit: float,
    guidance: float,
    insider: float,
    cash: float,
) -> int:
    value = (
        risk * W_RISK
        + audit * W_AUDIT
        + guidance * W_GUIDANCE
        + insider * W_INSIDER
        + cash * W_CASH
    )
    return int(round(_clamp(value)))


async def compute_structural_health(
    session: AsyncSession,
    ticker: str,
    *,
    trigger_filing_id: Optional[UUID] = None,
) -> HealthComputation:
    ticker = ticker.upper()
    filings = await _quarterly_filings(session, ticker, limit=8)
    total_filings = int(
        await session.scalar(
            select(func.count())
            .select_from(Filing)
            .where(Filing.ticker == ticker, Filing.processing_status == "complete")
        )
        or 0
    )

    if total_filings < MIN_FILINGS_FOR_SCORE:
        return HealthComputation(
            composite_score=INSUFFICIENT_DATA_SCORE,
            score_label=INSUFFICIENT_DATA_LABEL,
            score_color=INSUFFICIENT_DATA_COLOR,
            component_risk_factors=NEUTRAL_GUIDANCE_SCORE,
            component_audit=NEUTRAL_GUIDANCE_SCORE,
            component_guidance=NEUTRAL_GUIDANCE_SCORE,
            component_insider=NEUTRAL_INSIDER_SCORE,
            component_cash=NEUTRAL_GUIDANCE_SCORE,
            positive_signals=[],
            negative_signals=[],
            insufficient_data=True,
        )

    prev_row = await session.scalar(
        select(HealthScore)
        .where(HealthScore.ticker == ticker)
        .order_by(desc(HealthScore.calculated_at), desc(HealthScore.id))
        .limit(1)
    )

    prev_risk = prev_row.component_risk_factors if prev_row else None
    prev_audit = prev_row.component_audit if prev_row else None
    prev_guidance = prev_row.component_guidance if prev_row else None
    prev_insider = prev_row.component_insider if prev_row else None
    prev_cash = prev_row.component_cash if prev_row else None

    chunks_by_filing: dict[UUID, list[Chunk]] = {}
    for filing in filings:
        chunks_by_filing[filing.id] = await _fetch_chunks(session, filing.id)

    trigger = None
    if trigger_filing_id:
        trigger = await session.get(Filing, trigger_filing_id)
    if trigger is None and filings:
        trigger = filings[-1]
    current_chunks = chunks_by_filing.get(trigger.id, []) if trigger else []

    risk_s, risk_pos, risk_neg = _compute_risk_component(filings, chunks_by_filing, prev_risk)
    audit_s, audit_pos, audit_neg = _compute_audit_component(current_chunks, prev_audit)

    transcripts = await _latest_transcripts(session, ticker, limit=8)
    guidance_s, guid_pos, guid_neg, _ = _compute_guidance_component(
        transcripts, filings, chunks_by_filing, prev_guidance
    )

    insider_rows = await _insider_transactions(session, ticker)
    insider_s, ins_pos, ins_neg = _compute_insider_component(insider_rows, prev_insider)

    cash_s, cash_pos, cash_neg = _compute_cash_component(filings, chunks_by_filing, prev_cash)

    composite = _composite_from_components(risk_s, audit_s, guidance_s, insider_s, cash_s)
    label = get_health_score_label(composite)
    color = get_health_score_color(composite)

    all_positive = risk_pos + audit_pos + guid_pos + ins_pos + cash_pos
    all_negative = risk_neg + audit_neg + guid_neg + ins_neg + cash_neg
    pos_top, neg_top = _top_signals(all_positive, all_negative, 3)

    return HealthComputation(
        composite_score=composite,
        score_label=label,
        score_color=color,
        component_risk_factors=risk_s,
        component_audit=audit_s,
        component_guidance=guidance_s,
        component_insider=insider_s,
        component_cash=cash_s,
        positive_signals=pos_top,
        negative_signals=neg_top,
        insufficient_data=False,
    )


async def calculate_health_score(ticker: str, filing_id: UUID) -> HealthScore:
    """Persist structural health after a filing is processed."""
    ticker = ticker.upper()
    async with AsyncSessionLocal() as session:
        result = await compute_structural_health(
            session, ticker, trigger_filing_id=filing_id
        )

        prior = await session.scalar(
            select(HealthScore)
            .where(HealthScore.ticker == ticker)
            .order_by(desc(HealthScore.calculated_at), desc(HealthScore.id))
            .limit(1)
        )
        previous_score = float(prior.composite_score or prior.score or 0) if prior else None

        now = datetime.now(timezone.utc)
        health = HealthScore(
            ticker=ticker,
            score=float(result.composite_score),
            composite_score=float(result.composite_score),
            previous_score=previous_score,
            calculated_at=now,
            filing_id=filing_id,
            health_label=result.score_label,
            score_label=result.score_label,
            score_color=result.score_color,
            component_risk_factors=result.component_risk_factors,
            component_audit=result.component_audit,
            component_guidance=result.component_guidance,
            component_insider=result.component_insider,
            component_cash=result.component_cash,
            positive_signals=result.positive_signals,
            negative_signals=result.negative_signals,
            insufficient_data=result.insufficient_data,
        )
        session.add(health)

        company = await session.scalar(select(Company).where(Company.ticker == ticker))
        if company:
            company.current_health_score = float(result.composite_score)
            company.health_score_label = result.score_label
            if company.build_status == "building":
                company.build_status = "ready"

        await session.commit()
        await session.refresh(health)
        logger.info(
            "Structural health %s: %s (%s) risk=%.1f audit=%.1f guidance=%.1f insider=%.1f cash=%.1f",
            ticker,
            result.composite_score,
            result.score_label,
            result.component_risk_factors,
            result.component_audit,
            result.component_guidance,
            result.component_insider,
            result.component_cash,
        )
        return health


async def refresh_portfolio_health_score(ticker: str) -> Optional[HealthScore]:
    """Recalculate using the latest complete filing."""
    ticker = ticker.upper()
    async with AsyncSessionLocal() as session:
        latest = await session.scalar(
            select(Filing)
            .where(Filing.ticker == ticker, Filing.processing_status == "complete")
            .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
            .limit(1)
        )
        if latest is None:
            return None
    return await calculate_health_score(ticker, latest.id)
