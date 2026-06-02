"""Generate earnings aftermath analysis comparing transcript to subsequent filings."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import anthropic
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import AsyncSessionLocal
from backend.app.models import (
    Chunk,
    EarningsAftermath,
    Filing,
    Holding,
    Portfolio,
    Transcript,
    Watchlist,
)
from backend.services.push_notifications import send_push_notification

ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")

AFTERMATH_SYSTEM = """You are a forensic financial analyst. Compare earnings call transcript to subsequent filings.
Return ONLY valid JSON:
{
  "promises_vs_reality": [{"what_was_guided": "...", "what_happened": "...", "source_filing_id": "uuid", "verdict": "delivered"|"missed"|"exceeded"}],
  "tone_changes": [{"change": "...", "significance": "...", "source_filing_id": "uuid"}],
  "filing_changes_after_call": [{"section": "...", "change": "...", "source_filing_id": "uuid"}]
}
Use real filing UUIDs from context."""


async def _notify_subscribers(db: AsyncSession, ticker: str, transcript_id) -> None:
    portfolio_ids = await db.execute(
        select(Portfolio.user_id)
        .join(Holding, Holding.portfolio_id == Portfolio.id)
        .where(func.upper(Holding.ticker) == ticker.upper())
        .distinct()
    )
    watchlist_ids = await db.execute(
        select(Watchlist.user_id)
        .where(func.upper(Watchlist.ticker) == ticker.upper())
        .distinct()
    )
    user_ids = {row[0] for row in portfolio_ids.all()} | {row[0] for row in watchlist_ids.all()}
    for uid in user_ids:
        await send_push_notification(
            user_id=uid,
            title=f"{ticker.upper()} Earnings Aftermath Ready",
            body="See what management promised vs what they filed.",
            data={
                "ticker": ticker.upper(),
                "type": "earnings_aftermath",
                "transcript_id": str(transcript_id),
            },
        )


async def generate_aftermath_for_transcript(
    db: AsyncSession, transcript: Transcript
) -> Optional[dict[str, Any]]:
    ticker = transcript.ticker.upper()
    existing = await db.scalar(
        select(EarningsAftermath).where(EarningsAftermath.transcript_id == transcript.id)
    )
    if existing:
        return existing.analysis_json

    prev_transcript = await db.scalar(
        select(Transcript)
        .where(
            Transcript.ticker == ticker,
            Transcript.id != transcript.id,
            Transcript.earnings_date
            < (transcript.earnings_date or datetime.min.replace(tzinfo=timezone.utc)),
        )
        .order_by(desc(Transcript.earnings_date).nulls_last())
        .limit(1)
    )

    call_date = transcript.earnings_date
    post_10q = None
    if call_date:
        post_10q = await db.scalar(
            select(Filing)
            .where(
                Filing.ticker == ticker,
                Filing.filing_type.ilike("%10-Q%"),
                Filing.processing_status == "complete",
                Filing.filed_at > call_date,
            )
            .order_by(Filing.filed_at)
            .limit(1)
        )

    prev_10q = await db.scalar(
        select(Filing)
        .where(
            Filing.ticker == ticker,
            Filing.filing_type.ilike("%10-Q%"),
            Filing.processing_status == "complete",
        )
        .order_by(desc(Filing.filed_at).nulls_last())
        .limit(1)
    )

    parts = [
        f"Earnings aftermath analysis for {ticker}.",
        f"\nNEW TRANSCRIPT ({transcript.earnings_date}):\n{(transcript.prepared_remarks or '')[:8000]}",
    ]
    if prev_transcript:
        parts.append(
            f"\nPREVIOUS TRANSCRIPT:\n{(prev_transcript.prepared_remarks or '')[:6000]}"
        )
    for label, filing in (("POST-CALL 10-Q", post_10q), ("PRIOR 10-Q", prev_10q)):
        if filing:
            chunks = await db.execute(
                select(Chunk)
                .where(Chunk.filing_id == filing.id)
                .order_by(Chunk.chunk_index)
                .limit(15)
            )
            text = "\n".join((c.raw_text or "")[:1200] for c in chunks.scalars().all())
            parts.append(f"\n{label} (filing_id={filing.id}):\n{text[:10000]}")

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=2500,
        system=AFTERMATH_SYSTEM,
        messages=[{"role": "user", "content": "\n".join(parts)}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    analysis = json.loads(cleaned)

    row = EarningsAftermath(
        ticker=ticker,
        transcript_id=transcript.id,
        analysis_json=analysis,
        generated_at=datetime.now(timezone.utc),
    )
    db.add(row)
    await db.flush()
    await _notify_subscribers(db, ticker, transcript.id)
    return analysis


async def run_aftermath_batch() -> int:
    """Process transcripts from last 24h without aftermath analysis."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    processed = 0
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Transcript)
            .where(
                Transcript.processing_status == "complete",
                Transcript.created_at >= since,
            )
            .order_by(desc(Transcript.earnings_date).nulls_last())
        )
        transcripts = list(result.scalars().all())
        for t in transcripts:
            existing = await db.scalar(
                select(EarningsAftermath).where(EarningsAftermath.transcript_id == t.id)
            )
            if existing:
                continue
            try:
                await generate_aftermath_for_transcript(db, t)
                processed += 1
            except Exception:
                continue
        await db.commit()
    return processed
