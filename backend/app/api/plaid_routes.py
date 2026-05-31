"""Plaid portfolio connection routes (sandbox or production via PLAID_ENV)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.models import Holding, Portfolio, User
from backend.app.plaid_client import (
    create_link_token,
    exchange_public_token,
    get_investment_holdings,
)
from backend.workers.alerts.activation import trigger_activation_sequence
from backend.workers.polling.on_demand_fetch import trigger_on_demand_fetch

router = APIRouter(tags=["plaid"])


class LinkTokenResponse(BaseModel):
    link_token: str


class ExchangeRequest(BaseModel):
    public_token: str


class HoldingOut(BaseModel):
    ticker: str
    company_name: Optional[str]
    quantity: Optional[float]
    market_value: Optional[float]


class ExchangeResponse(BaseModel):
    success: bool
    holdings: list[HoldingOut]


class PlaidStatusResponse(BaseModel):
    connected: bool


def _parse_plaid_holdings(plaid_data: dict[str, Any]) -> list[dict[str, Any]]:
    securities_by_id: dict[str, dict[str, Any]] = {
        s["security_id"]: s for s in plaid_data.get("securities", [])
    }
    parsed: list[dict[str, Any]] = []

    for holding in plaid_data.get("holdings", []):
        security = securities_by_id.get(holding.get("security_id"), {})
        ticker = (
            security.get("ticker_symbol")
            or security.get("isin")
            or security.get("cusip")
            or "UNKNOWN"
        )
        parsed.append(
            {
                "ticker": str(ticker).upper(),
                "company_name": security.get("name"),
                "quantity": holding.get("quantity"),
                "market_value": holding.get("institution_value"),
            }
        )
    return parsed


async def sync_holdings(
    session: AsyncSession,
    portfolio: Portfolio,
) -> list[Holding]:
    """Fetch holdings from Plaid and upsert into PostgreSQL."""
    if not portfolio.plaid_access_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Portfolio has no Plaid access token",
        )

    plaid_data = get_investment_holdings(portfolio.plaid_access_token)
    parsed = _parse_plaid_holdings(plaid_data)
    now = datetime.now(timezone.utc)

    existing_result = await session.execute(
        select(Holding).where(Holding.portfolio_id == portfolio.id)
    )
    existing_by_ticker = {h.ticker: h for h in existing_result.scalars().all()}
    seen_tickers: set[str] = set()
    updated: list[Holding] = []

    for item in parsed:
        ticker = item["ticker"]
        seen_tickers.add(ticker)
        holding = existing_by_ticker.get(ticker)
        if holding is None:
            holding = Holding(portfolio_id=portfolio.id, ticker=ticker)
            session.add(holding)
            existing_by_ticker[ticker] = holding

        holding.company_name = item.get("company_name")
        holding.quantity = item.get("quantity")
        holding.market_value = item.get("market_value")
        holding.last_updated = now
        updated.append(holding)

    for ticker, holding in existing_by_ticker.items():
        if ticker not in seen_tickers:
            await session.delete(holding)

    portfolio.last_synced = now
    await session.flush()
    return updated


@router.get("/status", response_model=PlaidStatusResponse)
async def plaid_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlaidStatusResponse:
    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    connected = bool(portfolio and portfolio.plaid_access_token)
    return PlaidStatusResponse(connected=connected)


@router.post("/link-token", response_model=LinkTokenResponse)
async def link_token(user: User = Depends(get_current_user)) -> LinkTokenResponse:
    try:
        token = create_link_token(user.id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Plaid link token creation failed: {exc}",
        ) from exc
    return LinkTokenResponse(link_token=token)


@router.post("/exchange", response_model=ExchangeResponse)
async def exchange_token(
    body: ExchangeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExchangeResponse:
    try:
        token_data = exchange_public_token(body.public_token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Plaid token exchange failed: {exc}",
        ) from exc

    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    if portfolio is None:
        portfolio = Portfolio(user_id=user.id)
        db.add(portfolio)
        await db.flush()

    portfolio.plaid_access_token = token_data["access_token"]
    portfolio.plaid_item_id = token_data["item_id"]

    holdings = await sync_holdings(db, portfolio)
    await db.commit()

    try:
        await trigger_on_demand_fetch([h.ticker for h in holdings], user.id)
    except Exception:
        pass

    try:
        await trigger_activation_sequence(user.id, portfolio.id)
    except Exception:
        pass

    return ExchangeResponse(
        success=True,
        holdings=[
            HoldingOut(
                ticker=h.ticker,
                company_name=h.company_name,
                quantity=h.quantity,
                market_value=h.market_value,
            )
            for h in holdings
        ],
    )


@router.post("/sync")
async def sync_portfolio(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    if not portfolio or not portfolio.plaid_access_token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No connected Plaid portfolio",
        )

    holdings = await sync_holdings(db, portfolio)
    await db.commit()

    try:
        await trigger_on_demand_fetch([h.ticker for h in holdings], user.id)
    except Exception:
        pass

    return {
        "success": True,
        "last_synced": portfolio.last_synced,
        "holdings": [
            {
                "ticker": h.ticker,
                "company_name": h.company_name,
                "quantity": h.quantity,
                "market_value": h.market_value,
            }
            for h in holdings
        ],
    }


@router.get("/holdings", response_model=list[HoldingOut])
async def get_holdings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HoldingOut]:
    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    if not portfolio:
        return []

    result = await db.execute(
        select(Holding).where(Holding.portfolio_id == portfolio.id)
    )
    holdings = result.scalars().all()
    return [
        HoldingOut(
            ticker=h.ticker,
            company_name=h.company_name,
            quantity=h.quantity,
            market_value=h.market_value,
        )
        for h in holdings
    ]
