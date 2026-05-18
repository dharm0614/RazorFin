"""Insider trading (Form 4) API routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.models import InsiderTransaction, User

router = APIRouter(tags=["insider"])


class InsiderTransactionItem(BaseModel):
    id: str
    ticker: str
    filer_name: Optional[str]
    filer_title: Optional[str]
    transaction_type: Literal["Buy", "Sell"]
    shares_amount: Optional[float]
    price_per_share: Optional[float]
    total_value: Optional[float]
    transaction_date: Optional[datetime]
    significance: Optional[str]
    summary: Optional[str]


class InsiderSummaryResponse(BaseModel):
    ticker: str
    total_buying_volume: float
    total_selling_volume: float
    net_sentiment: Literal["bullish", "bearish"]
    most_recent_significant: Optional[InsiderTransactionItem]


def _display_type(tx_type: Optional[str]) -> Literal["Buy", "Sell"]:
    return "Buy" if (tx_type or "").upper() == "P" else "Sell"


def _to_item(row: InsiderTransaction) -> InsiderTransactionItem:
    return InsiderTransactionItem(
        id=str(row.id),
        ticker=row.ticker,
        filer_name=row.filer_name,
        filer_title=row.filer_title,
        transaction_type=_display_type(row.transaction_type),
        shares_amount=row.shares_amount,
        price_per_share=row.price_per_share,
        total_value=row.total_value,
        transaction_date=row.transaction_date,
        significance=row.significance,
        summary=row.summary,
    )


@router.get("/{ticker}/transactions", response_model=list[InsiderTransactionItem])
async def insider_transactions(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InsiderTransactionItem]:
    _ = user
    ticker = ticker.upper()
    result = await db.execute(
        select(InsiderTransaction)
        .where(InsiderTransaction.ticker == ticker)
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(20)
    )
    return [_to_item(row) for row in result.scalars().all()]


@router.get("/{ticker}/summary", response_model=InsiderSummaryResponse)
async def insider_summary(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsiderSummaryResponse:
    _ = user
    ticker = ticker.upper()
    since = datetime.now(timezone.utc) - timedelta(days=90)

    result = await db.execute(
        select(InsiderTransaction).where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.transaction_date >= since,
        )
    )
    rows = list(result.scalars().all())

    buy_vol = sum(
        r.total_value or 0
        for r in rows
        if (r.transaction_type or "").upper() == "P"
    )
    sell_vol = sum(
        r.total_value or 0
        for r in rows
        if (r.transaction_type or "").upper() == "S"
    )
    sentiment: Literal["bullish", "bearish"] = (
        "bullish" if buy_vol >= sell_vol else "bearish"
    )

    sig_result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker == ticker,
            InsiderTransaction.significance.in_(("high", "medium")),
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(1)
    )
    recent_sig = sig_result.scalar_one_or_none()

    return InsiderSummaryResponse(
        ticker=ticker,
        total_buying_volume=float(buy_vol),
        total_selling_volume=float(sell_vol),
        net_sentiment=sentiment,
        most_recent_significant=_to_item(recent_sig) if recent_sig else None,
    )
