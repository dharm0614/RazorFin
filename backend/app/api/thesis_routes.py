"""Investment thesis API routes."""

from __future__ import annotations

import json
import os
from typing import List, Optional

import anthropic
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.models import InvestmentThesis, User

router = APIRouter(tags=["thesis"])

ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")


class ThesisRequest(BaseModel):
    why_own: Optional[str] = None
    price_target: Optional[float] = None
    key_assumptions: Optional[List[str]] = []
    exit_conditions: Optional[str] = None
    conviction_level: Optional[int] = 3


@router.get("/{ticker}")
async def get_thesis(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get investment thesis for a company."""
    symbol = ticker.upper().strip()
    thesis = await db.scalar(
        select(InvestmentThesis).where(
            InvestmentThesis.user_id == current_user.id,
            InvestmentThesis.ticker == symbol,
        )
    )
    if thesis is None:
        return {"ticker": symbol, "exists": False}

    assumptions = thesis.key_assumptions
    if isinstance(assumptions, str):
        try:
            assumptions = json.loads(assumptions)
        except json.JSONDecodeError:
            assumptions = []

    return {
        "exists": True,
        "ticker": thesis.ticker,
        "why_own": thesis.why_own,
        "price_target": float(thesis.price_target) if thesis.price_target is not None else None,
        "key_assumptions": assumptions or [],
        "exit_conditions": thesis.exit_conditions,
        "conviction_level": thesis.conviction_level,
        "created_at": thesis.created_at.isoformat() if thesis.created_at else None,
        "updated_at": thesis.updated_at.isoformat() if thesis.updated_at else None,
    }


@router.post("/{ticker}")
async def save_thesis(
    ticker: str,
    request: ThesisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create or update investment thesis for a company."""
    symbol = ticker.upper().strip()
    conviction = request.conviction_level if request.conviction_level is not None else 3
    conviction = max(1, min(5, conviction))
    assumptions = request.key_assumptions or []

    existing = await db.scalar(
        select(InvestmentThesis).where(
            InvestmentThesis.user_id == current_user.id,
            InvestmentThesis.ticker == symbol,
        )
    )
    if existing:
        existing.why_own = request.why_own
        existing.price_target = request.price_target
        existing.key_assumptions = assumptions
        existing.exit_conditions = request.exit_conditions
        existing.conviction_level = conviction
    else:
        db.add(
            InvestmentThesis(
                user_id=current_user.id,
                ticker=symbol,
                why_own=request.why_own,
                price_target=request.price_target,
                key_assumptions=assumptions,
                exit_conditions=request.exit_conditions,
                conviction_level=conviction,
            )
        )
    await db.commit()
    return {"success": True, "ticker": symbol}


@router.delete("/{ticker}")
async def delete_thesis(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete investment thesis."""
    symbol = ticker.upper().strip()
    await db.execute(
        text(
            """
            DELETE FROM investment_theses
            WHERE user_id = :user_id AND ticker = :ticker
            """
        ),
        {"user_id": str(current_user.id), "ticker": symbol},
    )
    await db.commit()
    return {"success": True}


@router.post("/{ticker}/analyze")
async def analyze_thesis_against_filings(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Analyze how recent filing changes align with the investment thesis."""
    symbol = ticker.upper().strip()

    thesis_result = await db.execute(
        text(
            """
            SELECT why_own, key_assumptions, exit_conditions, price_target
            FROM investment_theses
            WHERE user_id = :user_id AND ticker = :ticker
            """
        ),
        {"user_id": str(current_user.id), "ticker": symbol},
    )
    thesis = thesis_result.fetchone()
    if not thesis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No thesis found for this company",
        )

    changes_result = await db.execute(
        text(
            """
            SELECT a.summary, f.filing_type, a.delivered_at
            FROM alerts a
            LEFT JOIN filings f ON f.id = a.filing_id
            WHERE a.ticker = :ticker
              AND a.user_id = :user_id
              AND a.material_changes_detected = TRUE
              AND a.delivered_at > NOW() - INTERVAL '90 days'
            ORDER BY a.delivered_at DESC
            LIMIT 10
            """
        ),
        {"user_id": str(current_user.id), "ticker": symbol},
    )
    changes = changes_result.fetchall()

    if not changes:
        return {
            "analysis": (
                "No material filing changes detected in the last 90 days. "
                "Your thesis assumptions have not been challenged or confirmed by recent filings."
            ),
            "alignment": "neutral",
            "ticker": symbol,
            "changes_analyzed": 0,
        }

    changes_text = "\n".join(
        f"- {c.filing_type or 'Filing'} ({c.delivered_at}): {c.summary or 'Material change'}"
        for c in changes
    )
    assumptions = thesis.key_assumptions
    if isinstance(assumptions, str):
        try:
            assumptions = json.loads(assumptions)
        except json.JSONDecodeError:
            assumptions = assumptions

    prompt = f"""An investor has this thesis for {symbol}:

Why they own it: {thesis.why_own}
Key assumptions: {assumptions}
Exit conditions: {thesis.exit_conditions}
Price target: ${thesis.price_target}

Recent filing changes detected in the last 90 days:
{changes_text}

Analyze how these filing changes affect the investor's thesis. Be specific about which assumptions are supported or challenged. End with a one word alignment assessment: SUPPORTS, CHALLENGES, or NEUTRAL."""

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI analysis is not configured",
        )

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    analysis_parts: list[str] = []
    for block in response.content:
        if block.type == "text":
            analysis_parts.append(block.text)
    analysis_text = "".join(analysis_parts).strip()

    alignment = "neutral"
    upper = analysis_text.upper()
    if "CHALLENGES" in upper:
        alignment = "challenges"
    elif "SUPPORTS" in upper:
        alignment = "supports"

    return {
        "analysis": analysis_text,
        "alignment": alignment,
        "ticker": symbol,
        "changes_analyzed": len(changes),
    }
