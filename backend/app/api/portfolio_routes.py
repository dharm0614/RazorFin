"""Portfolio and company monitoring API routes."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.auth import get_current_user
from backend.app.database import get_db
from backend.app.api.insider_routes import InsiderTransactionItem, _to_item
from backend.app.filing_activity import (
    _is_unread_alert,
    alerts_for_filings,
    latest_filings_by_ticker,
)
from backend.app.models import (
    Alert,
    Company,
    Holding,
    InsiderTransaction,
    InvestmentThesis,
    Portfolio,
    User,
)
from backend.workers.polling.on_demand_fetch import (
    apply_fetch_timeouts,
    count_filings_for_ticker,
    trigger_on_demand_fetch,
)

router = APIRouter(tags=["portfolio"])

EARNINGS_SOON_DAYS = 30


def _company_earnings_date(company: Company | None) -> datetime | None:
    if not company:
        return None
    return company.next_earnings_date or company.expected_earnings_date


class AddCompanyRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)


class HoldingResponse(BaseModel):
    ticker: str
    company_name: Optional[str]
    quantity: Optional[float]
    market_value: Optional[float]
    last_updated: Optional[datetime]
    last_filing_date: Optional[datetime]
    last_filing_type: Optional[str]
    material_changes_detected: bool
    unread_changes: bool
    latest_filing_alert_id: Optional[str]
    latest_filing_id: Optional[str]
    unread_alert_count: int
    build_status: Optional[str]
    data_status: Optional[str]
    change_summary: Optional[str] = None
    conviction_level: Optional[int] = None


class PortfolioPulseResponse(BaseModel):
    total_companies: int
    filed_recently: int
    material_changes: int
    upcoming_earnings: int


class EarningsCalendarItem(BaseModel):
    ticker: str
    company_name: Optional[str]
    earnings_date: datetime
    days_until: int
    brief_available: bool


class AddCompanyResponse(BaseModel):
    status: str
    ticker: str
    estimated_minutes: Optional[int] = None


class MonitoredCompanyResponse(BaseModel):
    ticker: str
    company_name: Optional[str]
    build_status: str
    data_status: str
    last_filing_date: Optional[datetime]
    current_health_score: Optional[float]


async def _ensure_portfolio(session: AsyncSession, user_id) -> Portfolio:
    portfolio = await session.scalar(
        select(Portfolio).where(Portfolio.user_id == user_id)
    )
    if portfolio is None:
        portfolio = Portfolio(user_id=user_id)
        session.add(portfolio)
        await session.flush()
    return portfolio


async def _find_user_holding(
    session: AsyncSession, user_id, ticker: str
) -> Holding | None:
    """Find a holding by user and ticker (case-insensitive)."""
    normalized = ticker.strip().upper()
    if not normalized:
        return None
    result = await session.execute(
        select(Holding)
        .join(Portfolio, Holding.portfolio_id == Portfolio.id)
        .where(
            Portfolio.user_id == user_id,
            func.upper(Holding.ticker) == normalized,
        )
    )
    return result.scalars().first()


async def _ensure_holding(
    session: AsyncSession, portfolio_id, ticker: str
) -> Holding:
    ticker = ticker.strip().upper()
    holding = await session.scalar(
        select(Holding).where(
            Holding.portfolio_id == portfolio_id,
            func.upper(Holding.ticker) == ticker,
        )
    )
    if holding is None:
        company = await session.scalar(
            select(Company).where(func.upper(Company.ticker) == ticker)
        )
        holding = Holding(
            portfolio_id=portfolio_id,
            ticker=ticker,
            company_name=company.company_name if company else ticker,
            quantity=0.0,
            market_value=0.0,
            last_updated=datetime.now(timezone.utc),
            date_added=datetime.now(timezone.utc),
        )
        session.add(holding)
        await session.flush()
    elif holding.ticker != ticker:
        holding.ticker = ticker
        await session.flush()
    return holding


STARTER_PORTFOLIO_TICKERS = ("AAPL", "MSFT", "TSLA", "GOOGL", "AMZN")


async def seed_starter_portfolio_for_user(session: AsyncSession, user_id) -> None:
    """Add default holdings for new accounts. Caller must commit."""
    portfolio = await _ensure_portfolio(session, user_id)
    for ticker in STARTER_PORTFOLIO_TICKERS:
        await _ensure_holding(session, portfolio.id, ticker)


@router.get("/holdings", response_model=list[HoldingResponse])
async def get_portfolio_holdings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HoldingResponse]:
    await apply_fetch_timeouts()
    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    if not portfolio:
        return []

    result = await db.execute(
        select(Holding).where(Holding.portfolio_id == portfolio.id)
    )
    holdings = list(result.scalars().all())
    if not holdings:
        return []

    tickers = [h.ticker for h in holdings]
    companies_result = await db.execute(
        select(Company).where(Company.ticker.in_(tickers))
    )
    companies = {c.ticker.upper(): c for c in companies_result.scalars().all()}

    unread_result = await db.execute(
        select(Alert.ticker, func.count())
        .where(
            Alert.user_id == user.id,
            Alert.ticker.in_(tickers),
            Alert.opened_at.is_(None),
        )
        .group_by(Alert.ticker)
    )
    unread_map = {row[0]: int(row[1]) for row in unread_result.all()}

    latest_filings = await latest_filings_by_ticker(db, tickers)
    filing_ids = [f.id for f in latest_filings.values()]
    alert_map = await alerts_for_filings(db, user.id, filing_ids)

    thesis_result = await db.execute(
        select(InvestmentThesis.ticker, InvestmentThesis.conviction_level).where(
            InvestmentThesis.user_id == user.id,
            InvestmentThesis.ticker.in_(tickers),
        )
    )
    thesis_map = {row[0].upper(): row[1] for row in thesis_result.all()}

    responses: list[HoldingResponse] = []
    for holding in holdings:
        company = companies.get(holding.ticker.upper())
        latest = latest_filings.get(holding.ticker.upper())
        alert = alert_map.get(latest.id) if latest else None
        has_changes = alert is not None and alert.material_changes_detected
        responses.append(
            HoldingResponse(
                ticker=holding.ticker,
                company_name=holding.company_name or (company.company_name if company else None),
                quantity=holding.quantity,
                market_value=holding.market_value,
                last_updated=holding.last_updated,
                last_filing_date=latest.filed_at if latest else None,
                last_filing_type=latest.filing_type if latest else None,
                material_changes_detected=has_changes,
                unread_changes=has_changes and _is_unread_alert(alert),
                latest_filing_alert_id=str(alert.id) if alert else None,
                latest_filing_id=str(latest.id) if latest else None,
                unread_alert_count=unread_map.get(holding.ticker, 0),
                build_status=company.build_status if company else None,
                data_status=company.data_status if company else None,
                change_summary=(
                    (alert.change_summary or alert.summary) if alert else None
                ),
                conviction_level=thesis_map.get(holding.ticker.upper()),
            )
        )
    return responses


@router.get("/pulse", response_model=PortfolioPulseResponse)
async def portfolio_pulse(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PortfolioPulseResponse:
    holdings = await get_portfolio_holdings(user=user, db=db)
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=30)
    earnings_cutoff = now + timedelta(days=EARNINGS_SOON_DAYS)

    filed_recently = sum(
        1
        for h in holdings
        if h.last_filing_date and h.last_filing_date >= recent_cutoff
    )
    material_changes = sum(
        1 for h in holdings if h.material_changes_detected and h.unread_changes
    )

    tickers = [h.ticker for h in holdings]
    upcoming = 0
    if tickers:
        companies_result = await db.execute(
            select(Company).where(Company.ticker.in_(tickers))
        )
        for company in companies_result.scalars().all():
            ed = _company_earnings_date(company)
            if ed and ed.tzinfo is None:
                ed = ed.replace(tzinfo=timezone.utc)
            if ed and now <= ed <= earnings_cutoff:
                upcoming += 1

    return PortfolioPulseResponse(
        total_companies=len(holdings),
        filed_recently=filed_recently,
        material_changes=material_changes,
        upcoming_earnings=upcoming,
    )


@router.get("/earnings-calendar", response_model=list[EarningsCalendarItem])
async def earnings_calendar(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EarningsCalendarItem]:
    portfolio = await db.scalar(select(Portfolio).where(Portfolio.user_id == user.id))
    if not portfolio:
        return []

    result = await db.execute(
        select(Holding).where(Holding.portfolio_id == portfolio.id)
    )
    holdings = list(result.scalars().all())
    if not holdings:
        return []

    tickers = [h.ticker.upper() for h in holdings]
    companies_result = await db.execute(
        select(Company).where(Company.ticker.in_(tickers))
    )
    companies = {c.ticker.upper(): c for c in companies_result.scalars().all()}

    now = datetime.now(timezone.utc)
    horizon = now + timedelta(days=EARNINGS_SOON_DAYS)
    items: list[EarningsCalendarItem] = []

    for holding in holdings:
        company = companies.get(holding.ticker.upper())
        if not company:
            continue
        ed = _company_earnings_date(company)
        if not ed:
            continue
        if ed.tzinfo is None:
            ed = ed.replace(tzinfo=timezone.utc)
        if ed < now or ed > horizon:
            continue
        days_until = max(0, (ed - now).days)
        items.append(
            EarningsCalendarItem(
                ticker=holding.ticker,
                company_name=holding.company_name or company.company_name,
                earnings_date=ed,
                days_until=days_until,
                brief_available=days_until <= EARNINGS_SOON_DAYS,
            )
        )

    items.sort(key=lambda x: x.earnings_date)
    return items


@router.post("/companies/add", response_model=AddCompanyResponse)
async def add_company(
    body: AddCompanyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AddCompanyResponse:
    return await _add_company_impl(body.ticker, user, db)


@router.post("/holdings", response_model=AddCompanyResponse)
async def add_holding(
    body: AddCompanyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AddCompanyResponse:
    """Alias for POST /portfolio/companies/add."""
    return await _add_company_impl(body.ticker, user, db)


async def _add_company_impl(
    ticker_raw: str,
    user: User,
    db: AsyncSession,
) -> AddCompanyResponse:
    ticker = ticker_raw.strip().upper()
    company = await db.scalar(
        select(Company).where(func.upper(Company.ticker) == ticker)
    )
    filing_count = await count_filings_for_ticker(ticker)

    if company and filing_count >= 2 and company.data_status == "complete":
        portfolio = await _ensure_portfolio(db, user.id)
        await _ensure_holding(db, portfolio.id, ticker)
        await db.commit()
        from backend.services.company_enrichment import schedule_enrichment_if_missing

        asyncio.create_task(schedule_enrichment_if_missing(ticker))
        return AddCompanyResponse(status="ready", ticker=ticker)

    if company is None:
        company = Company(
            ticker=ticker,
            company_name=ticker,
            build_status="building",
            data_status="pending",
        )
        db.add(company)
    else:
        company.build_status = "building"
        company.data_status = "pending"

    portfolio = await _ensure_portfolio(db, user.id)
    await _ensure_holding(db, portfolio.id, ticker)
    await db.commit()

    queued = await trigger_on_demand_fetch([ticker], user.id)
    if queued:
        return AddCompanyResponse(
            status="building",
            ticker=ticker,
            estimated_minutes=5,
        )

    return AddCompanyResponse(status="ready", ticker=ticker)


@router.get("/companies", response_model=list[MonitoredCompanyResponse])
async def list_monitored_companies(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MonitoredCompanyResponse]:
    portfolio = await db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user.id)
        .options(selectinload(Portfolio.holdings))
    )
    if not portfolio or not portfolio.holdings:
        return []

    tickers = [h.ticker for h in portfolio.holdings]
    result = await db.execute(select(Company).where(Company.ticker.in_(tickers)))
    companies = {c.ticker: c for c in result.scalars().all()}

    return [
        MonitoredCompanyResponse(
            ticker=ticker,
            company_name=companies[ticker].company_name if ticker in companies else ticker,
            build_status=companies[ticker].build_status if ticker in companies else "unknown",
            data_status=companies[ticker].data_status if ticker in companies else "pending",
            last_filing_date=companies[ticker].last_filing_date if ticker in companies else None,
            current_health_score=companies[ticker].current_health_score
            if ticker in companies
            else None,
        )
        for ticker in tickers
    ]


@router.delete("/companies/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_company_from_portfolio(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _remove_holding_impl(ticker, user, db)


@router.delete("/holdings/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_holding(
    ticker: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Alias for DELETE /portfolio/companies/{ticker}."""
    await _remove_holding_impl(ticker, user, db)


async def _remove_holding_impl(ticker: str, user: User, db: AsyncSession) -> None:
    holding = await _find_user_holding(db, user.id, ticker)
    if holding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Holding not found",
        )

    await db.delete(holding)
    await db.commit()


@router.get("/insider-activity", response_model=list[InsiderTransactionItem])
async def portfolio_insider_activity(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InsiderTransactionItem]:
    portfolio = await db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user.id)
        .options(selectinload(Portfolio.holdings))
    )
    if not portfolio or not portfolio.holdings:
        return []

    tickers = [h.ticker.upper() for h in portfolio.holdings]
    result = await db.execute(
        select(InsiderTransaction)
        .where(
            InsiderTransaction.ticker.in_(tickers),
            InsiderTransaction.significance.in_(("high", "medium")),
        )
        .order_by(desc(InsiderTransaction.transaction_date).nulls_last())
        .limit(50)
    )
    return [_to_item(row) for row in result.scalars().all()]
