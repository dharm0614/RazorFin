"""Company comparison API routes."""

from __future__ import annotations

import json
import os
from typing import List

import anthropic
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.models import User
from backend.app.services.company_comparison import compare_companies_data

router = APIRouter(tags=["companies"])

ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")


class CompareAIRequest(BaseModel):
    tickers: List[str] = Field(min_length=2, max_length=3)
    question: str = Field(min_length=3, max_length=2000)


@router.get("/compare")
async def compare_companies(
    tickers: str = Query(..., description="Comma-separated tickers, e.g. AAPL,MSFT,GOOGL"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Compare 2–3 companies side by side."""
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()][:3]
    if len(ticker_list) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least 2 tickers to compare",
        )
    return await compare_companies_data(db, ticker_list, current_user.id)


@router.post("/compare/ai")
async def ai_compare_companies(
    request: CompareAIRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """AI-powered comparison of companies."""
    ticker_list = [t.strip().upper() for t in request.tickers if t.strip()][:3]
    if len(ticker_list) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least 2 tickers to compare",
        )

    comparison_data = await compare_companies_data(db, ticker_list, current_user.id)

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI comparison is not configured",
        )

    prompt = f"""You are a senior financial analyst comparing these companies for a serious investor.

Comparison data:
{json.dumps(comparison_data["comparison"], indent=2, default=str)}

User question: {request.question}

Answer the question directly using the data provided. Be specific with numbers.
Point out the most meaningful differences between the companies.
Keep your answer concise and actionable."""

    client = anthropic.AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}],
    )
    answer_parts: list[str] = []
    for block in response.content:
        if block.type == "text":
            answer_parts.append(block.text)

    return {
        "answer": "".join(answer_parts).strip(),
        "comparison_data": comparison_data,
    }
