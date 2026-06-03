"""Backfill key_metrics ROE, ROIC, P/E, and D/E using corrected FMP stable field mapping."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from sqlalchemy import text

from backend.app.database import engine
from backend.services.company_enrichment import _as_list, _safe_date, fmp_get

logger = logging.getLogger(__name__)

BATCH_SIZE = 5
BATCH_DELAY_SEC = 1.0


def _ratios_by_date(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_date: dict[str, dict[str, Any]] = {}
    for row in rows:
        date_key = row.get("date")
        if date_key:
            by_date[str(date_key)] = row
    return by_date


async def reseed_key_metrics_for_ticker(ticker: str) -> None:
    symbol = ticker.upper().strip()
    if not symbol:
        return

    async with httpx.AsyncClient() as client:
        quarterly_km = _as_list(
            await fmp_get(
                client,
                "key-metrics",
                symbol=symbol,
                params={"period": "quarter", "limit": 12},
            )
        )
        annual_km = _as_list(
            await fmp_get(
                client,
                "key-metrics",
                symbol=symbol,
                params={"period": "annual", "limit": 5},
            )
        )
        quarterly_ratios = _as_list(
            await fmp_get(
                client,
                "ratios",
                symbol=symbol,
                params={"period": "quarter", "limit": 12},
            )
        )
        annual_ratios = _as_list(
            await fmp_get(
                client,
                "ratios",
                symbol=symbol,
                params={"period": "annual", "limit": 5},
            )
        )

        all_km: list[tuple[dict[str, Any], str]] = [
            (item, "quarterly") for item in quarterly_km
        ]
        all_km += [(item, "annual") for item in annual_km]

        if not all_km:
            return

        ratios_q = _ratios_by_date(quarterly_ratios)
        ratios_a = _ratios_by_date(annual_ratios)

        async with engine.begin() as conn:
            for item, period_type in all_km:
                period_end = _safe_date(item.get("date"))
                if not period_end:
                    continue

                ratios = ratios_q if period_type == "quarterly" else ratios_a
                ratio_row = ratios.get(str(item.get("date")), {})

                pe = (
                    ratio_row.get("priceToEarningsRatio")
                    or ratio_row.get("priceToEarningsRatioTTM")
                    or item.get("peRatio")
                )
                debt_to_equity = (
                    ratio_row.get("debtToEquityRatio")
                    or ratio_row.get("debtToEquity")
                    or item.get("debtToEquity")
                )

                result = await conn.execute(
                    text(
                        """
                        UPDATE key_metrics SET
                            pe_ratio = :pe,
                            roe = :roe,
                            roic = :roic,
                            roa = :roa,
                            debt_to_equity = :de,
                            market_cap = :mktcap,
                            enterprise_value = :ev,
                            ev_to_sales = :ev_sales,
                            enterprise_value_over_ebitda = :ev_ebitda,
                            dividend_yield = :dy,
                            payout_ratio = :pr,
                            current_ratio = :cr
                        WHERE ticker = :ticker
                          AND period_end = :period_end
                          AND period_type = :period_type
                        """
                    ),
                    {
                        "ticker": symbol,
                        "period_end": period_end,
                        "period_type": period_type,
                        "pe": pe,
                        "roe": item.get("returnOnEquity") or item.get("roe"),
                        "roic": item.get("returnOnInvestedCapital")
                        or item.get("roic"),
                        "roa": item.get("returnOnAssets")
                        or item.get("returnOnTangibleAssets"),
                        "de": debt_to_equity,
                        "mktcap": item.get("marketCap"),
                        "ev": item.get("enterpriseValue"),
                        "ev_sales": item.get("evToSales"),
                        "ev_ebitda": item.get("evToEBITDA")
                        or item.get("enterpriseValueOverEBITDA"),
                        "dy": item.get("dividendYield"),
                        "pr": item.get("payoutRatio"),
                        "cr": item.get("currentRatio"),
                    },
                )
                if result.rowcount == 0:
                    logger.debug(
                        "No key_metrics row for %s %s %s",
                        symbol,
                        period_end,
                        period_type,
                    )


async def main() -> None:
    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT DISTINCT ticker FROM filings ORDER BY ticker")
        )
        tickers = [row[0] for row in result.fetchall() if row[0]]

    total = len(tickers)
    logger.info("Reseeding key metrics for %s tickers", total)

    for i in range(0, total, BATCH_SIZE):
        batch = tickers[i : i + BATCH_SIZE]
        results = await asyncio.gather(
            *[reseed_key_metrics_for_ticker(t) for t in batch],
            return_exceptions=True,
        )
        for ticker, res in zip(batch, results):
            if isinstance(res, Exception):
                logger.warning("Key metrics reseed failed for %s: %s", ticker, res)

        if i + BATCH_SIZE < total:
            await asyncio.sleep(BATCH_DELAY_SEC)

        if i > 0 and i % 50 == 0:
            logger.info("Progress: %s/%s", i, total)

    logger.info("Key metrics reseed complete")
    await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
