"""Async FMP HTTP client (Ultimate plan stable endpoints only)."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any, Optional

import httpx

from config import settings

logger = logging.getLogger(__name__)

FMP_BASE = "https://financialmodelingprep.com"
FMP_SLEEP_SEC = 0.1

STABLE_SEC_FILINGS = "/stable/sec-filings"
STABLE_SEC_FILINGS_SEARCH_SYMBOL = "/stable/sec-filings-search/symbol"
STABLE_EARNING_CALL_TRANSCRIPT = "/stable/earning-call-transcript"

TRANSCRIPT_YEARS_DEFAULT = (2024, 2025, 2026)
SEC_FILINGS_LOOKBACK_DAYS = 730
SEC_FILINGS_SEARCH_MAX_PAGES = 20


class FmpClient:
    def __init__(self, api_key: Optional[str] = None) -> None:
        key = (api_key or settings.fmp_api_key or "").strip()
        if not key:
            raise ValueError("FMP_API_KEY is not set")
        self._api_key = key
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> FmpClient:
        self._client = httpx.AsyncClient(timeout=120.0, follow_redirects=True)
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._client:
            await self._client.aclose()

    async def get_json(
        self,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        raise_for_status: bool = True,
    ) -> Any:
        assert self._client is not None
        query = dict(params or {})
        query["apikey"] = self._api_key
        url = path if path.startswith("http") else f"{FMP_BASE}{path}"
        response = await self._client.get(url, params=query)
        await asyncio.sleep(FMP_SLEEP_SEC)
        if raise_for_status:
            response.raise_for_status()
        return response.json()

    @staticmethod
    def _as_dict_rows(payload: Any) -> list[dict[str, Any]]:
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        if isinstance(payload, dict):
            for key in ("data", "filings", "results"):
                block = payload.get(key)
                if isinstance(block, list):
                    return [row for row in block if isinstance(row, dict)]
        return []

    async def stable_sec_filings(
        self,
        ticker: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """SEC filings for a ticker (stable). Tries ``sec-filings`` then search-by-symbol."""
        symbol = ticker.upper()
        rows = await self._stable_sec_filings_direct(symbol, limit=limit)
        if rows:
            return rows
        return await self._stable_sec_filings_search_symbol(symbol, limit=limit)

    async def _stable_sec_filings_direct(
        self,
        ticker: str,
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        assert self._client is not None
        query = {"ticker": ticker, "limit": limit, "apikey": self._api_key}
        url = f"{FMP_BASE}{STABLE_SEC_FILINGS}"
        response = await self._client.get(url, params=query)
        await asyncio.sleep(FMP_SLEEP_SEC)
        if response.status_code == 404:
            return []
        response.raise_for_status()
        rows = self._as_dict_rows(response.json())
        if rows:
            return rows
        return []

    async def _stable_sec_filings_search_symbol(
        self,
        ticker: str,
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        today = date.today()
        from_date = (today - timedelta(days=SEC_FILINGS_LOOKBACK_DAYS)).isoformat()
        to_date = today.isoformat()
        merged: list[dict[str, Any]] = []
        for page in range(SEC_FILINGS_SEARCH_MAX_PAGES):
            payload = await self.get_json(
                STABLE_SEC_FILINGS_SEARCH_SYMBOL,
                params={
                    "symbol": ticker,
                    "from": from_date,
                    "to": to_date,
                    "page": page,
                    "limit": limit,
                },
            )
            rows = self._as_dict_rows(payload)
            if not rows:
                break
            merged.extend(rows)
            if len(rows) < limit:
                break
        return merged

    async def stable_earning_call_transcripts_for_year(
        self,
        ticker: str,
        year: int,
    ) -> list[dict[str, Any]]:
        """Stable earning-call-transcript requires ``quarter``; fetch Q1–Q4."""
        symbol = ticker.upper()
        collected: list[dict[str, Any]] = []
        for quarter in (1, 2, 3, 4):
            try:
                payload = await self.get_json(
                    STABLE_EARNING_CALL_TRANSCRIPT,
                    params={"symbol": symbol, "year": year, "quarter": quarter},
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (402, 403, 404):
                    logger.warning(
                        "FMP transcript restricted %s %s Q%s: %s",
                        symbol,
                        year,
                        quarter,
                        exc.response.status_code,
                    )
                    continue
                raise
            rows = self._as_dict_rows(payload)
            for row in rows:
                row.setdefault("symbol", symbol)
                row.setdefault("year", year)
                if "quarter" not in row and "period" in row:
                    row["quarter"] = row.get("period")
            collected.extend(rows)
        return collected

    async def stable_earning_call_transcripts(
        self,
        ticker: str,
        *,
        years: tuple[int, ...] = TRANSCRIPT_YEARS_DEFAULT,
    ) -> list[dict[str, Any]]:
        seen: set[tuple[str, int, str]] = set()
        out: list[dict[str, Any]] = []
        for year in years:
            rows = await self.stable_earning_call_transcripts_for_year(ticker, year)
            for row in rows:
                sym = str(row.get("symbol") or ticker).upper()
                yr = int(row.get("year") or year)
                q = str(row.get("quarter") or row.get("period") or "")
                key = (sym, yr, q)
                if key in seen:
                    continue
                seen.add(key)
                out.append(row)
        return out

    async def earnings_calendar(
        self,
        from_date: str,
        to_date: str,
    ) -> list[dict[str, Any]]:
        """Upcoming earnings dates from FMP (stable then legacy v3)."""
        for path in ("/stable/earnings-calendar", "/api/v3/earning_calendar"):
            try:
                payload = await self.get_json(
                    path,
                    params={"from": from_date, "to": to_date},
                )
                rows = self._as_dict_rows(payload)
                if rows:
                    return rows
            except httpx.HTTPStatusError:
                continue
        return []

    async def earnings_for_symbol(self, ticker: str) -> list[dict[str, Any]]:
        """Per-symbol earnings history and upcoming dates (stable /earnings)."""
        symbol = ticker.strip().upper()
        if not symbol:
            return []
        try:
            payload = await self.get_json(
                "/stable/earnings",
                params={"symbol": symbol},
            )
            return self._as_dict_rows(payload)
        except httpx.HTTPStatusError as exc:
            logger.warning("FMP earnings for %s failed: %s", symbol, exc)
            return []
