"""Health score calculation from SEC filing chunk signals."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import AsyncSessionLocal
from backend.app.models import Chunk, Company, Filing, HealthScore

logger = logging.getLogger(__name__)

GOING_CONCERN_RE = re.compile(
    r"going\s+concern|substantial\s+doubt.*continue|ability\s+to\s+continue\s+as\s+a\s+going\s+concern",
    re.IGNORECASE,
)
LEGAL_PROCEEDING_RE = re.compile(
    r"legal\s+proceeding|litigation|lawsuit|regulatory\s+investigation",
    re.IGNORECASE,
)
REVENUE_RECOGNITION_RE = re.compile(
    r"revenue\s+recognition",
    re.IGNORECASE,
)
MATERIAL_WEAKNESS_RE = re.compile(
    r"material\s+weakness",
    re.IGNORECASE,
)
NO_MATERIAL_WEAKNESS_RE = re.compile(
    r"no\s+material\s+weakness|no\s+material\s+weaknesses",
    re.IGNORECASE,
)

AUDIT_SECTIONS = frozenset(
    {
        "Report of Independent Registered Public Accounting Firm",
        "Notes to Financial Statements",
        "Financial Statements",
        "General",
    }
)
LEGAL_SECTIONS = frozenset({"Legal Proceedings", "General"})
RISK_SECTION = "Risk Factors"
CONTROLS_SECTIONS = frozenset(
    {"Controls and Procedures", "Management Discussion and Analysis", "General"}
)


def get_health_score_color(score: float) -> str:
    """Return green, yellow, or red for a numeric health score."""
    if score > 70:
        return "green"
    if score >= 50:
        return "yellow"
    return "red"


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


def _has_pattern(text: str, pattern: re.Pattern[str]) -> bool:
    return bool(pattern.search(text))


def _risk_factors_length(chunks: list[Chunk]) -> int:
    text = _section_text(chunks, {RISK_SECTION})
    return len(text)


async def _fetch_chunks(session: AsyncSession, filing_id: UUID) -> list[Chunk]:
    result = await session.execute(
        select(Chunk).where(Chunk.filing_id == filing_id).order_by(Chunk.chunk_index)
    )
    return list(result.scalars().all())


async def _previous_complete_filing(
    session: AsyncSession, ticker: str, current: Filing
) -> Optional[Filing]:
    query = (
        select(Filing)
        .where(
            Filing.ticker == ticker,
            Filing.processing_status == "complete",
            Filing.id != current.id,
        )
        .order_by(desc(Filing.filed_at).nulls_last(), desc(Filing.id))
        .limit(1)
    )
    if current.filed_at:
        query = (
            select(Filing)
            .where(
                Filing.ticker == ticker,
                Filing.processing_status == "complete",
                Filing.id != current.id,
                Filing.filed_at < current.filed_at,
            )
            .order_by(desc(Filing.filed_at), desc(Filing.id))
            .limit(1)
        )
    return await session.scalar(query)


def _compute_score(
    current_chunks: list[Chunk],
    previous_chunks: Optional[list[Chunk]],
) -> float:
    score = 70.0

    audit_text = _section_text(current_chunks, AUDIT_SECTIONS)
    full_current = _all_text(current_chunks)
    prev_audit = (
        _section_text(previous_chunks, AUDIT_SECTIONS) if previous_chunks else ""
    )
    prev_full = _all_text(previous_chunks) if previous_chunks else ""

    gc_now = _has_pattern(audit_text, GOING_CONCERN_RE) or _has_pattern(
        full_current, GOING_CONCERN_RE
    )
    gc_before = _has_pattern(prev_audit, GOING_CONCERN_RE) or _has_pattern(
        prev_full, GOING_CONCERN_RE
    )

    if gc_now and not gc_before:
        score -= 30
    elif gc_now and gc_before:
        score -= 20
    elif not gc_now:
        score += 10

    legal_now = _has_pattern(
        _section_text(current_chunks, LEGAL_SECTIONS), LEGAL_PROCEEDING_RE
    )
    legal_before = (
        _has_pattern(_section_text(previous_chunks, LEGAL_SECTIONS), LEGAL_PROCEEDING_RE)
        if previous_chunks
        else False
    )
    if legal_now and not legal_before:
        score -= 15
    elif not legal_now or (legal_before and legal_now):
        if not legal_now or legal_before == legal_now:
            score += 5

    rev_now = _has_pattern(full_current, REVENUE_RECOGNITION_RE)
    rev_before = _has_pattern(prev_full, REVENUE_RECOGNITION_RE) if previous_chunks else False
    if rev_now and rev_before:
        rev_current_snip = REVENUE_RECOGNITION_RE.findall(full_current)
        rev_prev_snip = REVENUE_RECOGNITION_RE.findall(prev_full)
        if rev_current_snip != rev_prev_snip:
            score -= 10
        else:
            score += 5
    elif rev_now:
        score += 5

    controls_text = _section_text(current_chunks, CONTROLS_SECTIONS)
    if _has_pattern(controls_text, MATERIAL_WEAKNESS_RE):
        score -= 10
    elif _has_pattern(controls_text, NO_MATERIAL_WEAKNESS_RE):
        score += 5

    if previous_chunks:
        cur_len = _risk_factors_length(current_chunks)
        prev_len = _risk_factors_length(previous_chunks)
        if prev_len > 0:
            change = (cur_len - prev_len) / prev_len
            if change > 0.20:
                score -= 5
            elif change <= 0:
                score += 3

    return max(0.0, min(100.0, score))


async def calculate_health_score(ticker: str, filing_id: UUID) -> HealthScore:
    """
    Calculate and persist a health score for a processed filing.
    Updates the company row with current_health_score for quick reads.
    """
    ticker = ticker.upper()
    async with AsyncSessionLocal() as session:
        filing = await session.get(Filing, filing_id)
        if filing is None:
            raise ValueError(f"Filing {filing_id} not found")

        current_chunks = await _fetch_chunks(session, filing_id)
        previous_filing = await _previous_complete_filing(session, ticker, filing)
        previous_chunks = (
            await _fetch_chunks(session, previous_filing.id)
            if previous_filing
            else None
        )

        prior_score_row = await session.scalar(
            select(HealthScore)
            .where(HealthScore.ticker == ticker)
            .order_by(desc(HealthScore.calculated_at), desc(HealthScore.id))
            .limit(1)
        )
        previous_score = prior_score_row.score if prior_score_row else None

        score = _compute_score(current_chunks, previous_chunks)

        health = HealthScore(
            ticker=ticker,
            score=score,
            previous_score=previous_score,
            calculated_at=datetime.now(timezone.utc),
            filing_id=filing_id,
        )
        session.add(health)

        company = await session.scalar(select(Company).where(Company.ticker == ticker))
        if company:
            company.current_health_score = score
            if company.build_status == "building":
                company.build_status = "ready"

        await session.commit()
        await session.refresh(health)
        logger.info("Health score for %s filing %s: %.1f", ticker, filing_id, score)
        return health
