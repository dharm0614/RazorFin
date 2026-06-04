"""Decision support analysis — gather context and call Claude."""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

import anthropic
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Alert, Chunk, DecisionSupportCache, Filing, InsiderTransaction, Transcript
from backend.app.pinecone_client import get_index
from backend.app.rag.pipeline import embed_question

ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
CACHE_HOURS = 24

DECISION_SUPPORT_SYSTEM = """You are a forensic financial analyst. Analyze SEC filings, insider activity,
and earnings transcripts. Return ONLY valid JSON with this exact shape (no markdown):
{
  "going_well": [{"signal": "...", "source_filing_id": "uuid", "filing_type": "10-Q", "date": "YYYY-MM-DD"}],
  "watch_for": [{"signal": "...", "source_filing_id": "uuid", "filing_type": "10-Q", "date": "YYYY-MM-DD"}],
  "insider_activity": {
    "summary": "one line net insider sentiment",
    "net_sentiment": "bullish" | "bearish" | "neutral",
    "transactions": [{"name": "...", "role": "...", "type": "Purchase"|"Sale", "shares": 0, "value": 0, "date": "YYYY-MM-DD"}]
  }
}
Use real filing UUIDs from the context. Each signal must cite a source_filing_id that appears in the context."""


async def _pinecone_filing_chunks(ticker: str, limit: int = 40) -> list[str]:
    """Retrieve representative filing chunks from Pinecone for the ticker."""
    try:
        vector = await embed_question(
            f"Quarterly financial filings risk factors revenue guidance for {ticker}"
        )
        index = get_index()
        result = await asyncio.to_thread(
            index.query,
            vector=vector,
            top_k=limit,
            include_metadata=True,
            filter={"ticker": {"$eq": ticker}, "source_type": {"$eq": "filing"}},
        )
        lines: list[str] = []
        for match in result.matches or []:
            meta = match.metadata or {}
            fid = meta.get("filing_id", "")
            ftype = meta.get("filing_type", "")
            section = meta.get("section_name", "")
            lines.append(f"[filing_id={fid} | {ftype} | {section}] (pinecone match)")
        return lines
    except Exception:
        return []


async def _gather_context(db: AsyncSession, ticker: str, user_id: UUID) -> str:
    parts: list[str] = [f"Analyze {ticker} for decision support."]

    filings_result = await db.execute(
        select(Filing)
        .where(
            Filing.ticker == ticker,
            Filing.processing_status == "complete",
            Filing.filing_type.in_(("10-K", "10-Q", "20-F", "6-K", "8-K")),
        )
        .order_by(desc(Filing.filed_at).nulls_last())
        .limit(8)
    )
    filings = list(filings_result.scalars().all())

    parts.append("\n=== FILING CHUNKS (last 8 quarters) ===")
    for f in filings:
        chunks = await db.execute(
            select(Chunk)
            .where(Chunk.filing_id == f.id)
            .order_by(Chunk.chunk_index)
            .limit(8)
        )
        for c in chunks.scalars().all():
            text = (c.raw_text or "")[:1500]
            filed = f.filed_at.date().isoformat() if f.filed_at else "unknown"
            parts.append(
                f"\n[filing_id={f.id} | {f.filing_type} | filed={filed} | section={c.section_name}]\n{text}"
            )

    parts.append("\n=== PINECONE FILING INDEX ===")
    parts.extend(await _pinecone_filing_chunks(ticker))

    alerts_result = await db.execute(
        select(Alert)
        .where(
            Alert.ticker == ticker,
            Alert.material_changes_detected.is_(True),
        )
        .order_by(desc(Alert.delivered_at).nulls_last())
        .limit(15)
    )
    parts.append("\n=== MATERIAL CHANGE ALERTS ===")
    for a in alerts_result.scalars().all():
        parts.append(
            f"- [{a.filing_id}] {a.change_summary or a.summary} ({a.delivered_at})"
        )

    since_12m = datetime.now(timezone.utc) - timedelta(days=365)
    insider_result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= since_12m,
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(30)
    )
    parts.append("\n=== INSIDER TRANSACTIONS (12 months) ===")
    for r in insider_result.scalars().all():
        ttype = "Purchase" if (r.transaction_type or "").upper() == "P" else "Sale"
        parts.append(
            f"- {r.filer_name} ({r.filer_title}): {ttype} {r.shares_amount} shares "
            f"@ ${r.price_per_share} = ${r.total_value} on {r.transaction_date}"
        )

    transcripts_result = await db.execute(
        select(Transcript)
        .where(Transcript.ticker == ticker)
        .order_by(desc(Transcript.earnings_date).nulls_last())
        .limit(4)
    )
    parts.append("\n=== EARNINGS GUIDANCE (last 4 transcripts) ===")
    for t in transcripts_result.scalars().all():
        excerpt = (t.prepared_remarks or t.qa_section or "")[:4000]
        parts.append(f"\n[{t.fiscal_quarter} {t.fiscal_year} | {t.earnings_date}]\n{excerpt}")

    for label, ftype in (("10-K", "10-K"), ("10-Q", "10-Q")):
        latest = await db.scalar(
            select(Filing)
            .where(
                Filing.ticker == ticker,
                Filing.filing_type.ilike(f"%{ftype}%"),
                Filing.processing_status == "complete",
            )
            .order_by(desc(Filing.filed_at).nulls_last())
            .limit(1)
        )
        if latest:
            risk_chunks = await db.execute(
                select(Chunk)
                .where(
                    Chunk.filing_id == latest.id,
                    Chunk.section_name.ilike("%risk%"),
                )
                .order_by(Chunk.chunk_index)
                .limit(10)
            )
            parts.append(f"\n=== RISK FACTORS ({label} filing_id={latest.id}) ===")
            for c in risk_chunks.scalars().all():
                parts.append((c.raw_text or "")[:2000])

    return "\n".join(parts)


def _parse_json_response(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _cache_is_fresh(generated_at: datetime) -> bool:
    gen = generated_at if generated_at.tzinfo else generated_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - gen <= timedelta(hours=CACHE_HOURS)


async def get_cached_analysis(
    db: AsyncSession,
    user_id: UUID,
    ticker: str,
    *,
    include_shared: bool = True,
) -> Optional[tuple[dict[str, Any], datetime]]:
    """User-specific cache first, then any fresh cache for this ticker (portfolio staples)."""
    ticker_u = ticker.upper()

    row = await db.scalar(
        select(DecisionSupportCache)
        .where(
            DecisionSupportCache.user_id == user_id,
            func.upper(DecisionSupportCache.ticker) == ticker_u,
        )
        .order_by(desc(DecisionSupportCache.generated_at))
        .limit(1)
    )
    if row and row.analysis_json and row.generated_at and _cache_is_fresh(row.generated_at):
        return row.analysis_json, row.generated_at

    if not include_shared:
        return None

    shared = await db.scalar(
        select(DecisionSupportCache)
        .where(func.upper(DecisionSupportCache.ticker) == ticker_u)
        .order_by(desc(DecisionSupportCache.generated_at))
        .limit(1)
    )
    if (
        shared
        and shared.analysis_json
        and shared.generated_at
        and _cache_is_fresh(shared.generated_at)
    ):
        return shared.analysis_json, shared.generated_at

    return None


async def generate_decision_support(
    db: AsyncSession, user_id: UUID, ticker: str
) -> tuple[dict[str, Any], datetime, bool]:
    """Returns (analysis, generated_at, cached)."""
    cached = await get_cached_analysis(db, user_id, ticker, include_shared=True)
    if cached:
        return cached[0], cached[1], True

    context = await _gather_context(db, ticker, user_id)
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=3000,
        system=DECISION_SUPPORT_SYSTEM,
        messages=[{"role": "user", "content": context}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    try:
        analysis = _parse_json_response(text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError("Analysis could not be parsed; please try again") from exc
    now = datetime.now(timezone.utc)

    row = DecisionSupportCache(
        ticker=ticker.upper(),
        user_id=user_id,
        analysis_json=analysis,
        generated_at=now,
    )
    db.add(row)
    await db.commit()

    return analysis, now, False
