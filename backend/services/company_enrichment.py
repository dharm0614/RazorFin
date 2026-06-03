"""Fetch and store complete FMP financial data for company AI context."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any, Optional

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import AsyncSessionLocal, engine
from config import settings

logger = logging.getLogger(__name__)

FMP_BASE = "https://financialmodelingprep.com/stable"
FMP_SLEEP_SEC = 0.12


def _fmp_key() -> str:
    key = (settings.fmp_api_key or "").strip()
    if not key:
        raise ValueError("FMP_API_KEY is not set")
    return key


async def fmp_get(
    client: httpx.AsyncClient,
    endpoint: str,
    *,
    symbol: str,
    params: Optional[dict[str, Any]] = None,
) -> Any:
    """Call FMP stable API (v3 legacy endpoints return 403 for new keys)."""
    query: dict[str, Any] = {"apikey": _fmp_key(), "symbol": symbol.upper()}
    if params:
        query.update(params)
    try:
        resp = await client.get(f"{FMP_BASE}/{endpoint}", params=query, timeout=30.0)
        await asyncio.sleep(FMP_SLEEP_SEC)
        if resp.status_code == 200:
            return resp.json()
        logger.warning(
            "FMP %s returned %s for %s: %s",
            endpoint,
            resp.status_code,
            symbol,
            resp.text[:200],
        )
    except Exception as exc:
        logger.warning("FMP request failed for %s/%s: %s", endpoint, symbol, exc)
    return None


def _as_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    return []


def _int_or_none(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parse_52_week_range(range_str: Optional[str]) -> tuple[Optional[float], Optional[float]]:
    if not range_str or "-" not in range_str:
        return None, None
    parts = [p.strip() for p in range_str.split("-", 1)]
    if len(parts) != 2:
        return None, None
    try:
        low = float(parts[0].replace(",", ""))
        high = float(parts[1].replace(",", ""))
        return low, high
    except ValueError:
        return None, None


def _safe_date(value: Any) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


async def enrich_company_completely(ticker: str) -> None:
    """
    Fetch and store everything FMP exposes for a ticker.
    Safe to call from background tasks; individual fetches log warnings on failure.
    """
    symbol = ticker.upper().strip()
    if not symbol:
        return
    logger.info("Starting complete enrichment for %s", symbol)

    # Run FMP fetch+write tasks sequentially so only one DB transaction is active
    # per ticker at a time (avoids QueuePool exhaustion during batch seeds).
    writers = (
        fetch_company_profile,
        fetch_financial_statements,
        fetch_key_metrics,
        fetch_analyst_estimates,
        fetch_price_targets,
        fetch_earnings_surprises,
        fetch_revenue_segments,
        fetch_executives,
        fetch_analyst_ratings,
        fetch_institutional_ownership,
        fetch_historical_prices,
        fetch_structured_transcripts,
        fetch_etf_holdings,
    )
    for idx, writer in enumerate(writers):
        try:
            await writer(symbol)
        except Exception as exc:
            logger.warning(
                "Enrichment task %s (%s) failed for %s: %s",
                idx,
                writer.__name__,
                symbol,
                exc,
            )

    logger.info("Complete enrichment finished for %s", symbol)


async def check_has_enrichment_data(session: AsyncSession, ticker: str) -> bool:
    symbol = ticker.upper()
    row = await session.execute(
        text(
            """
            SELECT EXISTS (
                SELECT 1 FROM company_profiles WHERE ticker = :ticker
            ) OR EXISTS (
                SELECT 1 FROM financial_metrics WHERE ticker = :ticker LIMIT 1
            ) AS has_data
            """
        ),
        {"ticker": symbol},
    )
    return bool(row.scalar())


async def fetch_company_profile(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        data = await fmp_get(client, "profile", symbol=ticker)
        rows = _as_list(data)
        if not rows:
            return
        p = rows[0]
        wk_low, wk_high = _parse_52_week_range(p.get("range"))
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO company_profiles (
                        ticker, company_name, description, sector, industry,
                        exchange, market_cap, employees, ceo,
                        headquarters_city, headquarters_state, headquarters_country,
                        website, ipo_date, is_etf, is_fund, beta,
                        last_dividend, dividend_yield, pe_ratio, pb_ratio,
                        ps_ratio, peg_ratio,
                        fifty_two_week_high, fifty_two_week_low,
                        average_volume, updated_at
                    ) VALUES (
                        :ticker, :name, :desc, :sector, :industry,
                        :exchange, :mktcap, :employees, :ceo,
                        :city, :state, :country, :website, :ipo,
                        :is_etf, :is_fund, :beta, :div, :div_yield,
                        :pe, :pb, :ps, :peg, :wk52h, :wk52l, :vol, NOW()
                    )
                    ON CONFLICT (ticker) DO UPDATE SET
                        company_name = EXCLUDED.company_name,
                        description = EXCLUDED.description,
                        sector = EXCLUDED.sector,
                        industry = EXCLUDED.industry,
                        market_cap = EXCLUDED.market_cap,
                        employees = EXCLUDED.employees,
                        ceo = EXCLUDED.ceo,
                        pe_ratio = EXCLUDED.pe_ratio,
                        pb_ratio = EXCLUDED.pb_ratio,
                        ps_ratio = EXCLUDED.ps_ratio,
                        peg_ratio = EXCLUDED.peg_ratio,
                        fifty_two_week_high = EXCLUDED.fifty_two_week_high,
                        fifty_two_week_low = EXCLUDED.fifty_two_week_low,
                        average_volume = EXCLUDED.average_volume,
                        updated_at = NOW()
                    """
                ),
                {
                    "ticker": ticker,
                    "name": p.get("companyName"),
                    "desc": p.get("description"),
                    "sector": p.get("sector"),
                    "industry": p.get("industry"),
                    "exchange": p.get("exchange") or p.get("exchangeShortName"),
                    "mktcap": p.get("marketCap") or p.get("mktCap"),
                    "employees": _int_or_none(p.get("fullTimeEmployees")),
                    "ceo": p.get("ceo"),
                    "city": p.get("city"),
                    "state": p.get("state"),
                    "country": p.get("country"),
                    "website": p.get("website"),
                    "ipo": _safe_date(p.get("ipoDate")),
                    "is_etf": bool(p.get("isEtf")),
                    "is_fund": bool(p.get("isFund")),
                    "beta": p.get("beta"),
                    "div": p.get("lastDiv"),
                    "div_yield": p.get("dividendYield"),
                    "pe": p.get("pe"),
                    "pb": p.get("priceToBook"),
                    "ps": p.get("priceToSalesTrailing12Months"),
                    "peg": p.get("pegRatio"),
                    "wk52h": wk_high,
                    "wk52l": wk_low,
                    "vol": p.get("averageVolume") or p.get("volAvg") or p.get("avgVolume"),
                },
            )


async def fetch_financial_statements(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        income_q = await fmp_get(
            client,
            "income-statement",
            symbol=ticker,
            params={"period": "quarter", "limit": 12},
        )
        income_a = await fmp_get(
            client, "income-statement", symbol=ticker, params={"period": "annual", "limit": 5}
        )
        cf_q = await fmp_get(
            client,
            "cash-flow-statement",
            symbol=ticker,
            params={"period": "quarter", "limit": 12},
        )
        cf_a = await fmp_get(
            client,
            "cash-flow-statement",
            symbol=ticker,
            params={"period": "annual", "limit": 5},
        )
        bs_q = await fmp_get(
            client,
            "balance-sheet-statement",
            symbol=ticker,
            params={"period": "quarter", "limit": 12},
        )
        bs_a = await fmp_get(
            client,
            "balance-sheet-statement",
            symbol=ticker,
            params={"period": "annual", "limit": 5},
        )

        all_income: list[tuple[dict[str, Any], str]] = [
            (i, "quarterly") for i in _as_list(income_q)
        ]
        all_income += [(i, "annual") for i in _as_list(income_a)]

        cf_by_date: dict[str, dict[str, Any]] = {}
        for item in _as_list(cf_q) + _as_list(cf_a):
            if item.get("date"):
                cf_by_date[str(item["date"])] = item

        bs_by_date: dict[str, dict[str, Any]] = {}
        for item in _as_list(bs_q) + _as_list(bs_a):
            if item.get("date"):
                bs_by_date[str(item["date"])] = item

        async with engine.begin() as conn:
            for item, period_type in all_income:
                date_key = item.get("date")
                if not date_key:
                    continue
                cf = cf_by_date.get(str(date_key), {})
                bs = bs_by_date.get(str(date_key), {})
                revenue = item.get("revenue") or 0
                gross = item.get("grossProfit") or 0
                op_inc = item.get("operatingIncome") or item.get("ebit") or 0
                net_inc = item.get("netIncome") or 0

                await conn.execute(
                    text(
                        """
                        INSERT INTO financial_metrics (
                            ticker, period_end, period_type,
                            revenue, net_income, eps_diluted, eps_basic,
                            gross_profit, operating_income, ebitda,
                            free_cash_flow, operating_cash_flow, capital_expenditure,
                            total_assets, total_debt, total_equity, cash_and_equivalents,
                            shares_outstanding, dividends_paid,
                            gross_margin, operating_margin, net_margin,
                            debt_to_equity, return_on_equity, return_on_assets,
                            revenue_growth_yoy, earnings_growth_yoy, updated_at
                        ) VALUES (
                            :ticker, :period_end, :period_type,
                            :revenue, :net_income, :eps_d, :eps_b,
                            :gross, :op_inc, :ebitda,
                            :fcf, :ocf, :capex,
                            :assets, :debt, :equity, :cash,
                            :shares, :divs,
                            :gm, :om, :nm,
                            :de, :roe, :roa,
                            :rev_growth, :earn_growth, NOW()
                        )
                        ON CONFLICT (ticker, period_end, period_type) DO UPDATE SET
                            revenue = EXCLUDED.revenue,
                            net_income = EXCLUDED.net_income,
                            eps_diluted = EXCLUDED.eps_diluted,
                            gross_margin = EXCLUDED.gross_margin,
                            operating_margin = EXCLUDED.operating_margin,
                            net_margin = EXCLUDED.net_margin,
                            free_cash_flow = EXCLUDED.free_cash_flow,
                            updated_at = NOW()
                        """
                    ),
                    {
                        "ticker": ticker,
                        "period_end": _safe_date(date_key),
                        "period_type": period_type,
                        "revenue": revenue,
                        "net_income": net_inc,
                        "eps_d": item.get("epsDiluted") or item.get("epsdiluted"),
                        "eps_b": item.get("eps"),
                        "gross": gross,
                        "op_inc": op_inc,
                        "ebitda": item.get("ebitda"),
                        "fcf": cf.get("freeCashFlow"),
                        "ocf": cf.get("operatingCashFlow"),
                        "capex": cf.get("capitalExpenditure"),
                        "assets": bs.get("totalAssets"),
                        "debt": bs.get("totalDebt"),
                        "equity": bs.get("totalStockholdersEquity"),
                        "cash": bs.get("cashAndCashEquivalents"),
                        "shares": item.get("weightedAverageShsOutDil")
                        or bs.get("commonStock"),
                        "divs": cf.get("dividendsPaid"),
                        "gm": (gross / revenue) if revenue else None,
                        "om": (op_inc / revenue) if revenue else None,
                        "nm": (net_inc / revenue) if revenue else None,
                        "de": item.get("debtEquityRatio"),
                        "roe": item.get("returnOnEquity"),
                        "roa": item.get("returnOnAssets"),
                        "rev_growth": item.get("revenueGrowth"),
                        "earn_growth": item.get("netIncomeGrowth"),
                    },
                )


def _ratios_by_date(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_date: dict[str, dict[str, Any]] = {}
    for row in rows:
        date_key = row.get("date")
        if date_key:
            by_date[str(date_key)] = row
    return by_date


async def fetch_key_metrics(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        quarterly = await fmp_get(
            client,
            "key-metrics",
            symbol=ticker,
            params={"period": "quarter", "limit": 12},
        )
        annual = await fmp_get(
            client,
            "key-metrics",
            symbol=ticker,
            params={"period": "annual", "limit": 5},
        )
        quarterly_ratios = await fmp_get(
            client,
            "ratios",
            symbol=ticker,
            params={"period": "quarter", "limit": 12},
        )
        annual_ratios = await fmp_get(
            client,
            "ratios",
            symbol=ticker,
            params={"period": "annual", "limit": 5},
        )
        all_metrics: list[tuple[dict[str, Any], str]] = [
            (m, "quarterly") for m in _as_list(quarterly)
        ]
        all_metrics += [(m, "annual") for m in _as_list(annual)]
        ratios_q = _ratios_by_date(_as_list(quarterly_ratios))
        ratios_a = _ratios_by_date(_as_list(annual_ratios))

        async with engine.begin() as conn:
            for item, period_type in all_metrics:
                period_end = _safe_date(item.get("date"))
                if not period_end:
                    continue
                ratio_row = (
                    ratios_q if period_type == "quarterly" else ratios_a
                ).get(str(item.get("date")), {})
                pe = (
                    ratio_row.get("priceToEarningsRatio")
                    or item.get("peRatio")
                )
                debt_to_equity = (
                    ratio_row.get("debtToEquityRatio")
                    or item.get("debtToEquity")
                )
                await conn.execute(
                    text(
                        """
                        INSERT INTO key_metrics (
                            ticker, period_end, period_type,
                            revenue_per_share, net_income_per_share,
                            operating_cash_flow_per_share, free_cash_flow_per_share,
                            book_value_per_share, market_cap, enterprise_value,
                            pe_ratio, price_to_sales, pb_ratio,
                            ev_to_sales, enterprise_value_over_ebitda,
                            debt_to_equity, debt_to_assets, net_debt_to_ebitda,
                            current_ratio, interest_coverage,
                            dividend_yield, payout_ratio,
                            roe, roa, roic, roce
                        ) VALUES (
                            :ticker, :period_end, :period_type,
                            :rps, :nips, :ocfps, :fcfps, :bvps,
                            :mktcap, :ev, :pe, :ps, :pb,
                            :ev_sales, :ev_ebitda, :de, :da, :nd_ebitda,
                            :cr, :ic, :dy, :pr, :roe, :roa, :roic, :roce
                        )
                        ON CONFLICT (ticker, period_end, period_type) DO UPDATE SET
                            pe_ratio = EXCLUDED.pe_ratio,
                            debt_to_equity = EXCLUDED.debt_to_equity,
                            market_cap = EXCLUDED.market_cap,
                            roe = EXCLUDED.roe,
                            roic = EXCLUDED.roic,
                            roa = EXCLUDED.roa
                        """
                    ),
                    {
                        "ticker": ticker,
                        "period_end": period_end,
                        "period_type": period_type,
                        "rps": item.get("revenuePerShare"),
                        "nips": item.get("netIncomePerShare"),
                        "ocfps": item.get("operatingCashFlowPerShare"),
                        "fcfps": item.get("freeCashFlowPerShare"),
                        "bvps": item.get("bookValuePerShare"),
                        "mktcap": item.get("marketCap"),
                        "ev": item.get("enterpriseValue"),
                        "pe": pe,
                        "ps": item.get("priceToSalesRatio"),
                        "pb": item.get("pbRatio"),
                        "ev_sales": item.get("evToSales"),
                        "ev_ebitda": item.get("evToEBITDA")
                        or item.get("enterpriseValueOverEBITDA"),
                        "de": debt_to_equity,
                        "da": item.get("debtToAssets"),
                        "nd_ebitda": item.get("netDebtToEBITDA"),
                        "cr": item.get("currentRatio"),
                        "ic": item.get("interestCoverage"),
                        "dy": item.get("dividendYield"),
                        "pr": item.get("payoutRatio"),
                        "roe": item.get("returnOnEquity") or item.get("roe"),
                        "roa": item.get("returnOnAssets")
                        or item.get("returnOnTangibleAssets"),
                        "roic": item.get("returnOnInvestedCapital") or item.get("roic"),
                        "roce": item.get("returnOnCapitalEmployed"),
                    },
                )


async def fetch_analyst_estimates(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        quarterly = await fmp_get(
            client,
            "analyst-estimates",
            symbol=ticker,
            params={"period": "quarter", "limit": 8},
        )
        annual = await fmp_get(
            client,
            "analyst-estimates",
            symbol=ticker,
            params={"period": "annual", "limit": 4},
        )
        all_est: list[tuple[dict[str, Any], str]] = [
            (e, "quarterly") for e in _as_list(quarterly)
        ]
        all_est += [(e, "annual") for e in _as_list(annual)]

        async with engine.begin() as conn:
            for item, period_type in all_est:
                period_end = _safe_date(item.get("date"))
                if not period_end:
                    continue
                await conn.execute(
                    text(
                        """
                        INSERT INTO analyst_estimates (
                            ticker, period_end, period_type,
                            estimated_revenue_avg, estimated_revenue_high, estimated_revenue_low,
                            estimated_eps_avg, estimated_eps_high, estimated_eps_low,
                            estimated_ebitda_avg, number_of_analysts, updated_at
                        ) VALUES (
                            :ticker, :period_end, :period_type,
                            :rev_avg, :rev_high, :rev_low,
                            :eps_avg, :eps_high, :eps_low,
                            :ebitda_avg, :analysts, NOW()
                        )
                        ON CONFLICT (ticker, period_end, period_type) DO UPDATE SET
                            estimated_eps_avg = EXCLUDED.estimated_eps_avg,
                            estimated_revenue_avg = EXCLUDED.estimated_revenue_avg,
                            updated_at = NOW()
                        """
                    ),
                    {
                        "ticker": ticker,
                        "period_end": period_end,
                        "period_type": period_type,
                        "rev_avg": item.get("revenueAvg") or item.get("estimatedRevenueAvg"),
                        "rev_high": item.get("revenueHigh") or item.get("estimatedRevenueHigh"),
                        "rev_low": item.get("revenueLow") or item.get("estimatedRevenueLow"),
                        "eps_avg": item.get("epsAvg") or item.get("estimatedEpsAvg"),
                        "eps_high": item.get("epsHigh") or item.get("estimatedEpsHigh"),
                        "eps_low": item.get("epsLow") or item.get("estimatedEpsLow"),
                        "ebitda_avg": item.get("ebitdaAvg") or item.get("estimatedEbitdaAvg"),
                        "analysts": item.get("numAnalystsRevenue")
                        or item.get("numberAnalystEstimatedRevenue"),
                    },
                )


async def fetch_price_targets(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        grades = _as_list(await fmp_get(client, "grades", symbol=ticker, params={"limit": 20}))
        consensus = _as_list(
            await fmp_get(client, "price-target-consensus", symbol=ticker)
        )
        async with engine.begin() as conn:
            for item in consensus[:1]:
                pub = _safe_date(item.get("lastUpdated")) or date.today()
                try:
                    await conn.execute(
                        text(
                            """
                            INSERT INTO price_targets (
                                ticker, published_date, analyst_company,
                                analyst_name, price_target, adj_price_target, rating
                            ) VALUES (
                                :ticker, :date, :company, :analyst,
                                :pt, :apt, :rating
                            )
                            ON CONFLICT (ticker, published_date, analyst_company) DO NOTHING
                            """
                        ),
                        {
                            "ticker": ticker,
                            "date": pub,
                            "company": "Consensus",
                            "analyst": None,
                            "pt": item.get("targetConsensus") or item.get("targetMedian"),
                            "apt": item.get("targetMedian"),
                            "rating": "Consensus",
                        },
                    )
                except Exception:
                    logger.debug("Skipped consensus target for %s", ticker, exc_info=True)

            for item in grades[:20]:
                pub = _safe_date(item.get("date"))
                if not pub:
                    continue
                try:
                    await conn.execute(
                        text(
                            """
                            INSERT INTO price_targets (
                                ticker, published_date, analyst_company,
                                analyst_name, price_target, adj_price_target, rating
                            ) VALUES (
                                :ticker, :date, :company, :analyst,
                                :pt, :apt, :rating
                            )
                            ON CONFLICT (ticker, published_date, analyst_company) DO NOTHING
                            """
                        ),
                        {
                            "ticker": ticker,
                            "date": pub,
                            "company": item.get("gradingCompany") or "Unknown",
                            "analyst": None,
                            "pt": None,
                            "apt": None,
                            "rating": item.get("newGrade"),
                        },
                    )
                except Exception:
                    logger.debug("Skipped grade row for %s", ticker, exc_info=True)


async def fetch_earnings_surprises(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        data = _as_list(await fmp_get(client, "earnings", symbol=ticker, params={"limit": 16}))
        async with engine.begin() as conn:
            for item in data[:12]:
                period_end = _safe_date(item.get("date"))
                if not period_end:
                    continue
                try:
                    actual = item.get("epsActual") or item.get("actualEarningResult")
                    estimated = item.get("epsEstimated") or item.get("estimatedEarning")
                    if actual is None and estimated is None:
                        continue
                    surprise = (
                        (actual - estimated) if actual is not None and estimated else None
                    )
                    surprise_pct = (
                        (surprise / abs(estimated) * 100)
                        if surprise is not None and estimated
                        else None
                    )
                    await conn.execute(
                        text(
                            """
                            INSERT INTO earnings_surprises (
                                ticker, period_end, actual_eps, estimated_eps,
                                surprise_amount, surprise_percent
                            ) VALUES (
                                :ticker, :date, :actual, :estimated, :surprise, :surprise_pct
                            )
                            ON CONFLICT (ticker, period_end) DO UPDATE SET
                                actual_eps = EXCLUDED.actual_eps,
                                surprise_percent = EXCLUDED.surprise_percent
                            """
                        ),
                        {
                            "ticker": ticker,
                            "date": period_end,
                            "actual": actual,
                            "estimated": estimated,
                            "surprise": surprise,
                            "surprise_pct": surprise_pct,
                        },
                    )
                except Exception:
                    logger.debug("Skipped earnings surprise for %s", ticker, exc_info=True)


async def fetch_revenue_segments(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        data = _as_list(
            await fmp_get(
                client,
                "revenue-product-segmentation",
                symbol=ticker,
                params={"structure": "flat"},
            )
        )
        async with engine.begin() as conn:
            for period_data in data[:8]:
                period_end = _safe_date(period_data.get("date"))
                segments = period_data.get("data")
                if not period_end or not isinstance(segments, dict):
                    continue
                for segment_name, revenue in segments.items():
                    try:
                        await conn.execute(
                            text(
                                """
                                INSERT INTO revenue_segments (
                                    ticker, period_end, segment_name, revenue
                                ) VALUES (:ticker, :date, :segment, :revenue)
                                ON CONFLICT (ticker, period_end, segment_name) DO UPDATE SET
                                    revenue = EXCLUDED.revenue
                                """
                            ),
                            {
                                "ticker": ticker,
                                "date": period_end,
                                "segment": str(segment_name)[:255],
                                "revenue": revenue,
                            },
                        )
                    except Exception:
                        logger.debug("Skipped segment %s for %s", segment_name, ticker)


async def fetch_executives(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        data = _as_list(await fmp_get(client, "key-executives", symbol=ticker))
        if not data:
            return
        async with engine.begin() as conn:
            for item in data:
                name = item.get("name")
                title = item.get("title") or ""
                if not name:
                    continue
                try:
                    await conn.execute(
                        text(
                            """
                            INSERT INTO company_executives (
                                ticker, name, title, pay, currency_pay,
                                gender, year_born, title_since, updated_at
                            ) VALUES (
                                :ticker, :name, :title, :pay, :currency,
                                :gender, :born, :since, NOW()
                            )
                            ON CONFLICT (ticker, name, title) DO UPDATE SET
                                pay = EXCLUDED.pay,
                                updated_at = NOW()
                            """
                        ),
                        {
                            "ticker": ticker,
                            "name": name,
                            "title": title,
                            "pay": item.get("pay"),
                            "currency": item.get("currencyPay"),
                            "gender": item.get("gender"),
                            "born": item.get("yearBorn"),
                            "since": _safe_date(item.get("titleSince")),
                        },
                    )
                except Exception:
                    logger.debug("Skipped executive row for %s", ticker, exc_info=True)


async def fetch_analyst_ratings(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        rows = _as_list(await fmp_get(client, "ratings-snapshot", symbol=ticker))
        if not rows:
            return
        item = rows[0]
        rating_date = date.today()
        async with engine.begin() as conn:
            try:
                await conn.execute(
                    text(
                        """
                        INSERT INTO analyst_ratings (
                            ticker, date, rating, rating_score,
                            rating_recommendation, dcf_score, dcf_recommendation,
                            roe_score, roe_recommendation, roa_score, roa_recommendation,
                            de_score, de_recommendation, pe_score, pe_recommendation,
                            pb_score, pb_recommendation
                        ) VALUES (
                            :ticker, :date, :rating, :score, :rec,
                            :dcf_s, :dcf_r, :roe_s, :roe_r,
                            :roa_s, :roa_r, :de_s, :de_r,
                            :pe_s, :pe_r, :pb_s, :pb_r
                        )
                        ON CONFLICT (ticker, date) DO UPDATE SET
                            rating = EXCLUDED.rating,
                            rating_score = EXCLUDED.rating_score
                        """
                    ),
                    {
                        "ticker": ticker,
                        "date": rating_date,
                        "rating": item.get("rating"),
                        "score": item.get("overallScore") or item.get("ratingScore"),
                        "rec": item.get("ratingRecommendation"),
                        "dcf_s": item.get("discountedCashFlowScore"),
                        "dcf_r": None,
                        "roe_s": item.get("returnOnEquityScore"),
                        "roe_r": None,
                        "roa_s": item.get("returnOnAssetsScore"),
                        "roa_r": None,
                        "de_s": item.get("debtToEquityScore"),
                        "de_r": None,
                        "pe_s": item.get("priceToEarningsScore"),
                        "pe_r": None,
                        "pb_s": item.get("priceToBookScore"),
                        "pb_r": None,
                    },
                )
            except Exception:
                logger.debug("Skipped rating row for %s", exc_info=True)


def _institutional_year_quarter() -> tuple[int, int]:
    """Most recent quarter typically available in 13F analytics."""
    today = date.today()
    month = today.month
    q = (month - 1) // 3 + 1
    if q == 1:
        return today.year - 1, 4
    return today.year, q - 1


def _parse_fiscal_quarter(period: Any) -> Optional[str]:
    """Normalize to Q1–Q4 strings to match existing transcripts rows."""
    if period is None:
        return None
    label = str(period).upper().strip()
    if label.startswith("Q") and len(label) >= 2:
        try:
            qnum = int(label[1:])
            if 1 <= qnum <= 4:
                return f"Q{qnum}"
        except ValueError:
            return None
    return None


async def fetch_institutional_ownership(ticker: str) -> None:
    year, quarter = _institutional_year_quarter()
    async with httpx.AsyncClient() as client:
        data = _as_list(
            await fmp_get(
                client,
                "institutional-ownership/extract-analytics/holder",
                symbol=ticker,
                params={"year": year, "quarter": quarter, "limit": 20},
            )
        )
        if not data:
            year, quarter = year - 1, 4
            data = _as_list(
                await fmp_get(
                    client,
                    "institutional-ownership/extract-analytics/holder",
                    symbol=ticker,
                    params={"year": year, "quarter": quarter, "limit": 20},
                )
            )
        if not data:
            return

        async with engine.begin() as conn:
            for item in data:
                reported = _safe_date(item.get("date"))
                investor = item.get("investorName")
                if not reported or not investor:
                    continue
                try:
                    await conn.execute(
                        text(
                            """
                            INSERT INTO institutional_ownership (
                                ticker, reported_date, investor_name,
                                shares_held, date_reported, change_in_shares,
                                change_percent, shares_percent_of_portfolio
                            ) VALUES (
                                :ticker, :reported_date, :investor,
                                :shares, :date_rep, :change_shares,
                                :change_pct, :pct_portfolio
                            )
                            ON CONFLICT (ticker, reported_date, investor_name)
                            DO UPDATE SET
                                shares_held = EXCLUDED.shares_held,
                                change_in_shares = EXCLUDED.change_in_shares,
                                change_percent = EXCLUDED.change_percent
                            """
                        ),
                        {
                            "ticker": ticker,
                            "reported_date": reported,
                            "investor": investor[:255],
                            "shares": item.get("sharesNumber"),
                            "date_rep": _safe_date(item.get("filingDate")),
                            "change_shares": item.get("changeInSharesNumber"),
                            "change_pct": item.get("changeInSharesNumberPercentage"),
                            "pct_portfolio": item.get("ownership") or item.get("weight"),
                        },
                    )
                except Exception:
                    logger.debug(
                        "Skipped institutional row for %s", ticker, exc_info=True
                    )


async def fetch_historical_prices(ticker: str) -> None:
    from_date = (date.today() - timedelta(days=730)).isoformat()
    async with httpx.AsyncClient() as client:
        data = await fmp_get(
            client,
            "historical-price-eod/full",
            symbol=ticker,
            params={"from": from_date},
        )
        rows = _as_list(data)
        if not rows:
            return

        async with engine.begin() as conn:
            for item in rows:
                price_date = _safe_date(item.get("date"))
                if not price_date:
                    continue
                close = item.get("close")
                try:
                    await conn.execute(
                        text(
                            """
                            INSERT INTO stock_prices (
                                ticker, date, open, high, low,
                                close, adjusted_close, volume, change_percent
                            ) VALUES (
                                :ticker, :date, :open, :high, :low,
                                :close, :adj_close, :volume, :change_pct
                            )
                            ON CONFLICT (ticker, date) DO UPDATE SET
                                adjusted_close = EXCLUDED.adjusted_close,
                                close = EXCLUDED.close,
                                volume = EXCLUDED.volume,
                                change_percent = EXCLUDED.change_percent
                            """
                        ),
                        {
                            "ticker": ticker,
                            "date": price_date,
                            "open": item.get("open"),
                            "high": item.get("high"),
                            "low": item.get("low"),
                            "close": close,
                            "adj_close": item.get("adjClose") or close,
                            "volume": item.get("volume"),
                            "change_pct": item.get("changePercent") or item.get("change"),
                        },
                    )
                except Exception:
                    logger.debug("Skipped price row for %s", ticker, exc_info=True)


async def fetch_structured_transcripts(ticker: str) -> None:
    """Store FMP structured earnings transcripts in the transcripts table."""
    current_year = date.today().year
    years = [current_year, current_year - 1, current_year - 2]

    async with httpx.AsyncClient() as client:
        async with engine.begin() as conn:
            for year in years:
                for quarter in (1, 2, 3, 4):
                    data = _as_list(
                        await fmp_get(
                            client,
                            "earning-call-transcript",
                            symbol=ticker,
                            params={"year": year, "quarter": quarter},
                        )
                    )
                    if not data:
                        continue
                    item = data[0]
                    content = item.get("content")
                    if not content:
                        continue
                    fiscal_q = _parse_fiscal_quarter(item.get("period")) or f"Q{quarter}"
                    earnings_dt = _safe_date(item.get("date"))
                    try:
                        await conn.execute(
                            text(
                                """
                                INSERT INTO transcripts (
                                    id, ticker, fiscal_year, fiscal_quarter,
                                    earnings_date, raw_text, call_type,
                                    processing_status, source
                                ) VALUES (
                                    gen_random_uuid(), :ticker, :year, :quarter,
                                    :earnings_date, :content, 'earnings',
                                    'complete', 'fmp_structured'
                                )
                                ON CONFLICT (ticker, fiscal_year, fiscal_quarter)
                                DO UPDATE SET
                                    raw_text = EXCLUDED.raw_text,
                                    earnings_date = EXCLUDED.earnings_date,
                                    source = 'fmp_structured',
                                    processing_status = 'complete'
                                """
                            ),
                            {
                                "ticker": ticker,
                                "year": int(item.get("year") or year),
                                "quarter": fiscal_q,
                                "earnings_date": earnings_dt,
                                "content": str(content)[:500_000],
                            },
                        )
                    except Exception:
                        logger.debug(
                            "Skipped transcript %s %s Q%s",
                            ticker,
                            year,
                            quarter,
                            exc_info=True,
                        )


async def fetch_etf_holdings(ticker: str) -> None:
    async with httpx.AsyncClient() as client:
        exposure = _as_list(
            await fmp_get(client, "etf/asset-exposure", symbol=ticker, params={"limit": 50})
        )
        profile_rows = _as_list(await fmp_get(client, "profile", symbol=ticker))
        is_etf = bool(profile_rows and profile_rows[0].get("isEtf"))

        async with engine.begin() as conn:
            for item in exposure:
                etf_symbol = (item.get("symbol") or "").upper()
                if not etf_symbol:
                    continue
                try:
                    await conn.execute(
                        text(
                            """
                            INSERT INTO etf_holdings (
                                etf_ticker, held_ticker, name,
                                shares_number, weight_percentage, market_value, updated_at
                            ) VALUES (
                                :etf, :held, :name,
                                :shares, :weight, :value, NOW()
                            )
                            ON CONFLICT (etf_ticker, held_ticker) DO UPDATE SET
                                weight_percentage = EXCLUDED.weight_percentage,
                                market_value = EXCLUDED.market_value,
                                shares_number = EXCLUDED.shares_number,
                                updated_at = NOW()
                            """
                        ),
                        {
                            "etf": etf_symbol,
                            "held": ticker,
                            "name": etf_symbol,
                            "shares": item.get("sharesNumber"),
                            "weight": item.get("weightPercentage"),
                            "value": _int_or_none(item.get("marketValue")),
                        },
                    )
                except Exception:
                    logger.debug("Skipped ETF exposure row for %s", ticker, exc_info=True)

            if is_etf:
                holdings = _as_list(
                    await fmp_get(
                        client, "etf/holdings", symbol=ticker, params={"limit": 50}
                    )
                )
                for item in holdings:
                    held = (item.get("asset") or item.get("symbol") or "").upper()
                    if not held:
                        continue
                    try:
                        await conn.execute(
                            text(
                                """
                                INSERT INTO etf_holdings (
                                    etf_ticker, held_ticker, name,
                                    shares_number, weight_percentage, market_value, updated_at
                                ) VALUES (
                                    :etf, :held, :name,
                                    :shares, :weight, :value, NOW()
                                )
                                ON CONFLICT (etf_ticker, held_ticker) DO UPDATE SET
                                    weight_percentage = EXCLUDED.weight_percentage,
                                    market_value = EXCLUDED.market_value,
                                    shares_number = EXCLUDED.shares_number,
                                    updated_at = NOW()
                            """
                            ),
                            {
                                "etf": ticker,
                                "held": held,
                                "name": item.get("name"),
                                "shares": item.get("sharesNumber"),
                                "weight": item.get("weightPercentage"),
                                "value": _int_or_none(item.get("marketValue")),
                            },
                        )
                    except Exception:
                        logger.debug(
                            "Skipped ETF constituent for %s", ticker, exc_info=True
                        )


def _fmt_money(value: Any, billions: bool = True) -> str:
    if value is None:
        return "N/A"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if billions:
        return f"${num / 1e9:.2f}B"
    return f"${num / 1e6:.0f}M"


def _fmt_pct(value: Any) -> str:
    if value is None:
        return "N/A"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if abs(num) <= 1.5:
        num *= 100
    return f"{num:.1f}%"


def _has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.lower() in ("none", "n/a", "null"):
            return False
    return True


async def get_combined_earnings_history(conn: Any, ticker: str) -> str:
    """
    Map earnings_surprises announcement dates to financial_metrics fiscal periods
    by matching the closest quarterly period_end within 45 days of the announcement.
    """
    rows = (
        await conn.execute(
            text(
                """
                SELECT
                    es.period_end AS announcement_date,
                    es.actual_eps,
                    es.estimated_eps,
                    es.surprise_percent,
                    fm.period_end AS fiscal_period_end,
                    fm.revenue,
                    fm.gross_margin,
                    fm.net_margin,
                    fm.eps_diluted AS fm_eps,
                    sp.change_percent AS stock_reaction
                FROM earnings_surprises es
                LEFT JOIN LATERAL (
                    SELECT period_end, revenue, gross_margin, net_margin, eps_diluted
                    FROM financial_metrics
                    WHERE ticker = es.ticker
                      AND period_type = 'quarterly'
                      AND ABS(period_end - es.period_end::date) < 45
                    ORDER BY ABS(period_end - es.period_end::date)
                    LIMIT 1
                ) fm ON true
                LEFT JOIN LATERAL (
                    SELECT change_percent
                    FROM stock_prices
                    WHERE ticker = es.ticker
                      AND date = es.period_end::date
                    LIMIT 1
                ) sp ON true
                WHERE es.ticker = :ticker
                  AND es.actual_eps IS NOT NULL
                ORDER BY es.period_end DESC
                LIMIT 8
                """
            ),
            {"ticker": ticker.upper()},
        )
    ).mappings().all()

    if not rows:
        return ""

    lines = ["EARNINGS HISTORY (actual vs estimate with stock reaction):"]
    for r in rows:
        surprise_pct = r.get("surprise_percent")
        fiscal_end = r.get("fiscal_period_end")
        announced = r.get("announcement_date")
        period_label = str(announced)
        if fiscal_end and fiscal_end != announced:
            period_label = f"{announced} (fiscal Q end {fiscal_end})"

        parts: list[str] = []
        actual = r.get("actual_eps")
        estimated = r.get("estimated_eps")
        if _has_value(actual) and _has_value(estimated):
            parts.append(
                f"EPS ${float(actual):.2f} vs Est ${float(estimated):.2f}"
            )
        elif _has_value(actual):
            parts.append(f"EPS ${float(actual):.2f}")

        if _has_value(surprise_pct):
            beat_miss = "BEAT" if float(surprise_pct) > 0 else "MISSED"
            parts.append(f"{beat_miss} by {abs(float(surprise_pct)):.1f}%")

        revenue = r.get("revenue")
        if _has_value(revenue):
            parts.append(f"Revenue {_fmt_money(revenue)}")

        gross_margin = r.get("gross_margin")
        if _has_value(gross_margin):
            parts.append(f"Gross Margin {_fmt_pct(gross_margin)}")

        net_margin = r.get("net_margin")
        if _has_value(net_margin):
            parts.append(f"Net Margin {_fmt_pct(net_margin)}")

        reaction = r.get("stock_reaction")
        if _has_value(reaction):
            sign = "+" if float(reaction) > 0 else ""
            parts.append(f"Stock {sign}{float(reaction):.1f}% on earnings day")

        if parts:
            lines.append(f"  {period_label}: {' | '.join(parts)}")

    return "\n".join(lines) if len(lines) > 1 else ""


async def get_complete_company_context(ticker: str) -> str:
    """Formatted structured context for AI chat from enriched tables."""
    symbol = ticker.upper().strip()
    if not symbol:
        return ""

    context_parts: list[str] = []

    async with engine.connect() as conn:
        profile = (
            await conn.execute(
                text("SELECT * FROM company_profiles WHERE ticker = :ticker"),
                {"ticker": symbol},
            )
        ).mappings().first()

        if profile:
            profile_lines = [
                f"COMPANY PROFILE: {profile.get('company_name') or symbol} ({symbol})"
            ]
            sector_parts: list[str] = []
            if _has_value(profile.get("sector")):
                sector_parts.append(f"Sector: {profile.get('sector')}")
            if _has_value(profile.get("industry")):
                sector_parts.append(f"Industry: {profile.get('industry')}")
            if sector_parts:
                profile_lines.append(" | ".join(sector_parts))

            detail_parts: list[str] = []
            if _has_value(profile.get("ceo")):
                detail_parts.append(f"CEO: {profile.get('ceo')}")
            if _has_value(profile.get("employees")):
                detail_parts.append(f"Employees: {int(profile['employees']):,}")
            if detail_parts:
                profile_lines.append(" | ".join(detail_parts))

            cap_parts: list[str] = []
            if _has_value(profile.get("market_cap")):
                cap_parts.append(
                    f"Market Cap: ${float(profile['market_cap']) / 1e9:.1f}B"
                )
            if _has_value(profile.get("exchange")):
                cap_parts.append(f"Exchange: {profile.get('exchange')}")
            if cap_parts:
                profile_lines.append(" | ".join(cap_parts))

            desc = profile.get("description")
            if _has_value(desc):
                profile_lines.append(f"Description: {str(desc)[:500]}...")
            context_parts.append("\n".join(profile_lines))

        combined_earnings = await get_combined_earnings_history(conn, symbol)
        if combined_earnings:
            context_parts.append(combined_earnings)

        estimates = (
            await conn.execute(
                text(
                    """
                    SELECT * FROM analyst_estimates
                    WHERE ticker = :ticker AND period_type = 'quarterly'
                    ORDER BY period_end DESC LIMIT 4
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if estimates:
            lines = ["ANALYST ESTIMATES (upcoming quarters):"]
            for e in estimates:
                est_parts: list[str] = []
                if _has_value(e.get("estimated_revenue_avg")):
                    est_parts.append(
                        f"Est. Revenue: {_fmt_money(e.get('estimated_revenue_avg'))}"
                    )
                if _has_value(e.get("estimated_eps_avg")):
                    est_parts.append(
                        f"Est. EPS: ${float(e['estimated_eps_avg']):.2f}"
                    )
                if _has_value(e.get("number_of_analysts")):
                    est_parts.append(f"Analysts: {e.get('number_of_analysts')}")
                if est_parts:
                    lines.append(
                        f"  Period ending {e.get('period_end')}: "
                        + " | ".join(est_parts)
                    )
            if len(lines) > 1:
                context_parts.append("\n".join(lines))

        price_row = (
            await conn.execute(
                text(
                    """
                    SELECT date, close, change_percent
                    FROM stock_prices
                    WHERE ticker = :ticker
                    ORDER BY date DESC
                    LIMIT 1
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().first()

        if price_row and _has_value(price_row.get("close")):
            stock_parts = [
                f"Latest Close: ${float(price_row['close']):.2f} ({price_row['date']})"
            ]
            if _has_value(price_row.get("change_percent")):
                stock_parts.append(
                    f"Day Change: {float(price_row['change_percent']):.2f}%"
                )
            context_parts.append(
                "RECENT STOCK DATA:\n  " + " | ".join(stock_parts)
            )

        inst_rows = (
            await conn.execute(
                text(
                    """
                    SELECT DISTINCT ON (investor_name)
                        investor_name, shares_held, change_in_shares,
                        change_percent, reported_date
                    FROM institutional_ownership
                    WHERE ticker = :ticker
                    ORDER BY investor_name, reported_date DESC
                    LIMIT 10
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if inst_rows:
            lines = ["TOP INSTITUTIONAL HOLDERS:"]
            for i in inst_rows:
                if not _has_value(i.get("investor_name")):
                    continue
                inst_parts: list[str] = [str(i.get("investor_name"))]
                if _has_value(i.get("shares_held")):
                    inst_parts.append(f"{float(i['shares_held']) / 1e6:.1f}M shares")
                change_shares = i.get("change_in_shares")
                if _has_value(change_shares):
                    if float(change_shares) > 0:
                        direction = "↑"
                    elif float(change_shares) < 0:
                        direction = "↓"
                    else:
                        direction = "→"
                    inst_parts.append(direction)
                if _has_value(i.get("change_percent")):
                    inst_parts.append(
                        f"{abs(float(i['change_percent'])):.1f}% last quarter"
                    )
                lines.append(f"  {' '.join(inst_parts)}")
            if len(lines) > 1:
                context_parts.append("\n".join(lines))

        etf_rows = (
            await conn.execute(
                text(
                    """
                    SELECT etf_ticker, weight_percentage, market_value
                    FROM etf_holdings
                    WHERE held_ticker = :ticker
                    ORDER BY weight_percentage DESC NULLS LAST
                    LIMIT 8
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if etf_rows:
            lines = [f"ETFs WITH EXPOSURE TO {symbol}:"]
            for row in etf_rows:
                if _has_value(row.get("etf_ticker")) and _has_value(
                    row.get("weight_percentage")
                ):
                    lines.append(
                        f"  {row.get('etf_ticker')}: "
                        f"{float(row['weight_percentage']):.2f}% weight"
                    )
            if len(lines) > 1:
                context_parts.append("\n".join(lines))

        etf_holdings_rows = (
            await conn.execute(
                text(
                    """
                    SELECT held_ticker, name, weight_percentage
                    FROM etf_holdings
                    WHERE etf_ticker = :ticker
                    ORDER BY weight_percentage DESC NULLS LAST
                    LIMIT 10
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if etf_holdings_rows:
            lines = [f"TOP HOLDINGS IN {symbol} (ETF):"]
            for row in etf_holdings_rows:
                label = row.get("held_ticker") or row.get("name")
                if _has_value(label) and _has_value(row.get("weight_percentage")):
                    lines.append(
                        f"  {label}: {float(row['weight_percentage']):.2f}%"
                    )
            if len(lines) > 1:
                context_parts.append("\n".join(lines))

        transcript_row = (
            await conn.execute(
                text(
                    """
                    SELECT fiscal_year, fiscal_quarter, earnings_date, source
                    FROM transcripts
                    WHERE ticker = :ticker
                      AND source IN ('fmp_structured', 'fmp')
                      AND raw_text IS NOT NULL
                    ORDER BY earnings_date DESC NULLS LAST
                    LIMIT 1
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().first()

        if transcript_row:
            fq = transcript_row.get("fiscal_quarter")
            quarter_label = (
                str(fq)
                if fq and str(fq).upper().startswith("Q")
                else f"Q{fq}"
            )
            context_parts.append(
                f"STRUCTURED EARNINGS TRANSCRIPT (FMP):\n"
                f"  Latest: FY{transcript_row.get('fiscal_year')} "
                f"{quarter_label} "
                f"({transcript_row.get('earnings_date')}) available in database"
            )

        targets = (
            await conn.execute(
                text(
                    """
                    SELECT * FROM price_targets
                    WHERE ticker = :ticker
                    ORDER BY published_date DESC LIMIT 5
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if targets:
            lines = ["RECENT ANALYST PRICE TARGETS:"]
            for t in targets:
                target_parts: list[str] = [str(t.get("published_date"))]
                if _has_value(t.get("analyst_company")):
                    target_parts.append(str(t.get("analyst_company")))
                if _has_value(t.get("price_target")):
                    target_parts.append(f"${float(t['price_target']):.2f}")
                if _has_value(t.get("rating")):
                    target_parts.append(f"({t.get('rating')})")
                if len(target_parts) > 1:
                    lines.append(f"  {' — '.join(target_parts)}")
            if len(lines) > 1:
                context_parts.append("\n".join(lines))

        execs = (
            await conn.execute(
                text(
                    """
                    SELECT * FROM company_executives
                    WHERE ticker = :ticker
                    ORDER BY pay DESC NULLS LAST LIMIT 8
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if execs:
            lines = ["KEY EXECUTIVES:"]
            for e in execs:
                line = f"  {e.get('name')} — {e.get('title')}"
                pay = e.get("pay")
                if pay:
                    line += f" (Pay: ${float(pay) / 1e6:.1f}M)"
                lines.append(line)
            context_parts.append("\n".join(lines))

        segments = (
            await conn.execute(
                text(
                    """
                    SELECT DISTINCT ON (segment_name) segment_name, revenue, period_end
                    FROM revenue_segments
                    WHERE ticker = :ticker
                    ORDER BY segment_name, period_end DESC
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().all()

        if segments:
            lines = ["REVENUE SEGMENTS (most recent):"]
            for s in segments:
                if _has_value(s.get("segment_name")) and _has_value(s.get("revenue")):
                    lines.append(
                        f"  {s.get('segment_name')}: {_fmt_money(s.get('revenue'))}"
                    )
            if len(lines) > 1:
                context_parts.append("\n".join(lines))

        rating = (
            await conn.execute(
                text(
                    """
                    SELECT * FROM analyst_ratings
                    WHERE ticker = :ticker
                    ORDER BY date DESC LIMIT 1
                    """
                ),
                {"ticker": symbol},
            )
        ).mappings().first()

        if rating:
            rating_lines = [f"ANALYST RATING (as of {rating.get('date')}):"]
            overall_parts: list[str] = []
            if _has_value(rating.get("rating")):
                overall_parts.append(str(rating.get("rating")))
            if _has_value(rating.get("rating_score")):
                overall_parts.append(f"Score {float(rating['rating_score']):.2f}/5")
            if _has_value(rating.get("rating_recommendation")):
                overall_parts.append(str(rating.get("rating_recommendation")))
            if overall_parts:
                rating_lines.append(f"  Overall: {' — '.join(overall_parts)}")

            sub_scores: list[str] = []
            for label, key in (
                ("DCF", "dcf_recommendation"),
                ("ROE", "roe_recommendation"),
                ("ROA", "roa_recommendation"),
                ("P/E", "pe_recommendation"),
                ("P/B", "pb_recommendation"),
                ("D/E", "de_recommendation"),
            ):
                if _has_value(rating.get(key)):
                    sub_scores.append(f"{label}: {rating.get(key)}")
            if sub_scores:
                rating_lines.append(f"  {' | '.join(sub_scores)}")
            if len(rating_lines) > 1:
                context_parts.append("\n".join(rating_lines))

    if not context_parts:
        return ""

    return (
        f"=== RAZORFIN COMPLETE STRUCTURED DATA FOR {symbol} ===\n"
        + "\n\n".join(context_parts)
    )


async def schedule_enrichment_if_missing(ticker: str) -> None:
    """Background-safe: enrich only when tables are empty for this ticker."""
    symbol = ticker.upper().strip()
    if not symbol:
        return
    async with AsyncSessionLocal() as session:
        has_data = await check_has_enrichment_data(session, symbol)
    if has_data:
        return
    try:
        await enrich_company_completely(symbol)
    except Exception:
        logger.exception("Background enrichment failed for %s", symbol)
