"""On-demand company build: ingest recent SEC filings and enqueue processing."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import httpx
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Company, Filing
from backend.workers.edgar.poller import (
    SEC_USER_AGENT,
    SecRateLimiter,
    accession_exists,
    build_filing_index_url,
    enqueue_filing_job,
    fetch_with_retry,
    find_primary_document_url,
    load_sec_ticker_map,
    resolve_ticker,
)

logger = logging.getLogger(__name__)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
BUILD_FILING_TYPES = ("10-K", "10-Q")
MAX_FILINGS_TO_INGEST = 3


def _pad_cik(cik: str) -> str:
    digits = "".join(ch for ch in cik if ch.isdigit())
    return digits.zfill(10)


async def _lookup_cik_from_sec(ticker: str) -> Optional[str]:
    async with httpx.AsyncClient(headers={"User-Agent": SEC_USER_AGENT}) as client:
        resp = await client.get(
            "https://www.sec.gov/files/company_tickers.json", timeout=60.0
        )
        resp.raise_for_status()
        data = resp.json()
    upper = ticker.upper()
    for entry in data.values():
        if str(entry.get("ticker", "")).upper() == upper:
            return str(entry.get("cik_str", "")).zfill(10)
    return None


async def _recent_accessions(cik: str) -> list[dict[str, Any]]:
    url = SUBMISSIONS_URL.format(cik=_pad_cik(cik))
    async with httpx.AsyncClient(headers={"User-Agent": SEC_USER_AGENT}) as client:
        resp = await client.get(url, timeout=60.0)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        payload = resp.json()

    recent = payload.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    accessions = recent.get("accessionNumber", [])
    filed_dates = recent.get("filingDate", [])
    results: list[dict[str, Any]] = []

    for form, accession, filed in zip(forms, accessions, filed_dates):
        base_form = (form or "").split("/")[0].upper()
        if base_form not in BUILD_FILING_TYPES:
            continue
        results.append(
            {
                "filing_type": base_form,
                "accession_number": (accession or "").replace("-", ""),
                "filed_at": datetime.strptime(filed, "%Y-%m-%d").replace(
                    tzinfo=timezone.utc
                )
                if filed
                else None,
            }
        )
        if len(results) >= MAX_FILINGS_TO_INGEST:
            break
    return results


async def run_on_demand_build(ticker: str) -> dict[str, Any]:
    """Fetch recent filings for a ticker and enqueue processing jobs."""
    ticker = ticker.upper()
    rate_limiter = SecRateLimiter()

    async with AsyncSessionLocal() as session:
        company = await session.scalar(select(Company).where(Company.ticker == ticker))
        if company is None:
            cik = await _lookup_cik_from_sec(ticker)
            company = Company(
                ticker=ticker,
                company_name=ticker,
                cik_number=cik,
                build_status="building",
            )
            session.add(company)
        else:
            company.build_status = "building"
        await session.commit()
        cik = company.cik_number

    if not cik:
        cik = await _lookup_cik_from_sec(ticker)
        if cik:
            async with AsyncSessionLocal() as session:
                company = await session.scalar(
                    select(Company).where(Company.ticker == ticker)
                )
                if company:
                    company.cik_number = cik
                    await session.commit()

    if not cik:
        async with AsyncSessionLocal() as session:
            company = await session.scalar(
                select(Company).where(Company.ticker == ticker)
            )
            if company:
                company.build_status = "failed"
                await session.commit()
        return {"ticker": ticker, "status": "failed", "error": "CIK not found"}

    accessions = await _recent_accessions(cik)
    ingested = 0

    async with httpx.AsyncClient(
        headers={"User-Agent": SEC_USER_AGENT},
        timeout=120.0,
        follow_redirects=True,
    ) as client:
        ticker_map = await load_sec_ticker_map(client, rate_limiter)
        for item in accessions:
            accession = item["accession_number"]
            async with AsyncSessionLocal() as session:
                if await accession_exists(session, accession):
                    continue

            try:
                async with AsyncSessionLocal() as session:
                    resolved = await resolve_ticker(
                        session, cik.lstrip("0"), ticker, ticker_map
                    )
                index_url = build_filing_index_url(cik, accession)
                index_html = await fetch_with_retry(
                    client, rate_limiter, index_url
                )
                doc_url = find_primary_document_url(
                    index_html, index_url, item["filing_type"]
                )
                if not doc_url:
                    continue
                raw_text = await fetch_with_retry(client, rate_limiter, doc_url)

                async with AsyncSessionLocal() as session:
                    filing = Filing(
                        ticker=resolved,
                        filing_type=item["filing_type"],
                        filed_at=item["filed_at"],
                        accession_number=accession,
                        raw_text=raw_text,
                        processing_status="pending",
                    )
                    session.add(filing)
                    await session.commit()
                    await session.refresh(filing)
                    await enqueue_filing_job(filing.id, resolved)
                    ingested += 1
            except Exception as exc:
                logger.exception(
                    "On-demand ingest failed for %s %s: %s",
                    ticker,
                    accession,
                    exc,
                )

    if ingested == 0:
        async with AsyncSessionLocal() as session:
            company = await session.scalar(
                select(Company).where(Company.ticker == ticker)
            )
            existing = await session.scalar(
                select(Filing)
                .where(Filing.ticker == ticker, Filing.processing_status == "complete")
                .limit(1)
            )
            if company and existing:
                company.build_status = "ready"
                await session.commit()

    return {"ticker": ticker, "status": "building", "filings_queued": ingested}
