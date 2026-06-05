"""
SEC EDGAR filing poller for RazorFin.

Polls Atom feeds for 10-K, 10-Q, and 8-K filings, ingests new documents into
PostgreSQL, and enqueues filing-processing jobs on Redis.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
import time as time_module
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any, Final, Optional
from urllib.parse import parse_qs, urljoin, urlparse
from uuid import UUID

import httpx
from arq.connections import ArqRedis, RedisSettings, create_pool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Company, Filing
from backend.app.redis_client import FILING_PROCESSING_QUEUE, REDIS_URL

logger = logging.getLogger(__name__)

SEC_USER_AGENT: Final[str] = "Mozilla/5.0 RazorFin/1.0 contact@razorfin.app"
POLL_INTERVAL_SECONDS: Final[int] = 300
MAX_REQUESTS_PER_SECOND: Final[float] = 10.0
MAX_RETRIES: Final[int] = 3
FILING_TYPES: Final[tuple[str, ...]] = ("10-K", "10-Q", "8-K", "4")

ATOM_URL_TEMPLATE: Final[str] = (
    "https://www.sec.gov/cgi-bin/browse-edgar"
    "?action=getcurrent&type={filing_type}&dateb=&owner=include&count=40"
    "&search_text=&output=atom"
)
SEC_TICKERS_URL: Final[str] = "https://www.sec.gov/files/company_tickers.json"
ATOM_NS: Final[str] = "http://www.w3.org/2005/Atom"
ATOM_NS_MAP: Final[dict[str, str]] = {"atom": ATOM_NS}


def _atom_tag(local_name: str) -> str:
    """Clark notation tag for Atom elements (reliable with ElementTree)."""
    return f"{{{ATOM_NS}}}{local_name}"


def _atom_find(parent: ET.Element, local_name: str) -> Optional[ET.Element]:
    return parent.find(_atom_tag(local_name))


def _atom_findall(parent: ET.Element, local_name: str) -> list[ET.Element]:
    return parent.findall(_atom_tag(local_name))

TITLE_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^(?P<filing_type>10-K(?:/A)?|10-Q(?:/A)?|8-K(?:/A)?|4(?:/A)?)\s*-\s*"
    r"(?P<company>.+?)\s*\((?P<cik>\d+)\)",
    re.IGNORECASE,
)

_arq_pool: Optional[ArqRedis] = None
_ticker_by_cik: dict[str, str] = {}


@dataclass(frozen=True, slots=True)
class EdgarFeedEntry:
    accession_number: str
    company_name: str
    cik: str
    filing_type: str
    filed_at: Optional[datetime]
    entry_url: str


@dataclass(frozen=True, slots=True)
class IngestedFiling:
    filing_id: UUID
    accession_number: str
    ticker: str
    filing_type: str
    cik: str


@dataclass
class PollCycleResult:
    feed_entries_found: int = 0
    skipped_existing: int = 0
    failed: int = 0
    newly_ingested: list[IngestedFiling] | None = None

    def __post_init__(self) -> None:
        if self.newly_ingested is None:
            self.newly_ingested = []


class SecRateLimiter:
    """Simple async rate limiter (max N requests per second)."""

    def __init__(self, max_per_second: float = MAX_REQUESTS_PER_SECOND) -> None:
        self._min_interval = 1.0 / max_per_second
        self._lock = asyncio.Lock()
        self._last_request_at = 0.0

    async def acquire(self) -> None:
        async with self._lock:
            now = time_module.monotonic()
            wait = self._last_request_at + self._min_interval - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_at = time_module.monotonic()


def _normalize_cik(cik: str) -> str:
    digits = re.sub(r"\D", "", cik)
    return digits.lstrip("0") or "0"


def _cik_lookup_keys(cik: str) -> tuple[str, str]:
    digits = re.sub(r"\D", "", cik)
    return digits.zfill(10), digits.lstrip("0") or "0"


def _element_text(element: Optional[ET.Element]) -> str:
    """Return all text content from an XML element (handles SEC Atom quirks)."""
    if element is None:
        return ""
    return "".join(element.itertext()).strip()


def _parse_accession_from_id(entry_el: ET.Element) -> Optional[str]:
    """Fallback: parse accession from Atom id (urn:tag:sec.gov,...:accession-number=...)."""
    id_el = _atom_find(entry_el, "id")
    if id_el is None:
        return None
    id_text = _element_text(id_el)
    if "accession-number=" in id_text:
        return id_text.split("accession-number=", 1)[1].strip()
    return None


def _parse_filed_at(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    value = value.strip()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None


def _parse_accession_from_url(url: str) -> Optional[str]:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if "accession_number" in query:
        return query["accession_number"][0]

    path_match = re.search(r"/data/(\d+)/(\d{18})/", parsed.path)
    if path_match:
        raw = path_match.group(2)
        return f"{raw[:10]}-{raw[10:12]}-{raw[12:]}"

    return None


def _parse_atom_entry(entry_el: ET.Element) -> Optional[EdgarFeedEntry]:
    title_el = _atom_find(entry_el, "title")
    updated_el = _atom_find(entry_el, "updated")
    title = unescape(_element_text(title_el))
    if not title:
        return None
    match = TITLE_PATTERN.match(title)
    if not match:
        logger.warning("Could not parse Atom title: %s", title)
        return None

    filing_type = match.group("filing_type").upper()
    if filing_type.endswith("/A"):
        filing_type = filing_type[:-2]
    company_name = match.group("company").strip()
    cik = _normalize_cik(match.group("cik"))
    filed_at = _parse_filed_at(_element_text(updated_el) or None)

    entry_url: Optional[str] = None
    for link_el in _atom_findall(entry_el, "link"):
        href = link_el.get("href")
        if href:
            entry_url = href
            if link_el.get("rel", "alternate") == "alternate":
                break

    if not entry_url:
        logger.warning("Atom entry missing link for %s", title)
        return None

    accession = _parse_accession_from_url(entry_url) or _parse_accession_from_id(entry_el)
    if not accession:
        logger.warning("Could not parse accession from URL: %s", entry_url)
        return None

    return EdgarFeedEntry(
        accession_number=accession,
        company_name=company_name,
        cik=cik,
        filing_type=filing_type,
        filed_at=filed_at,
        entry_url=entry_url,
    )


def parse_atom_feed(xml_text: str) -> list[EdgarFeedEntry]:
    """Parse SEC browse-edgar Atom XML into structured entries."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.error("Atom XML parse error: %s", exc)
        return []

    entries: list[EdgarFeedEntry] = []
    entry_elements = _atom_findall(root, "entry")

    for entry_el in entry_elements:
        try:
            parsed = _parse_atom_entry(entry_el)
            if parsed:
                entries.append(parsed)
        except Exception as exc:
            logger.error("Skipping malformed Atom entry: %s", exc, exc_info=True)

    return entries


def build_filing_index_url(cik: str, accession_number: str) -> str:
    """Build the EDGAR filing index page URL."""
    cik_path = _normalize_cik(cik)
    accession_nodash = accession_number.replace("-", "")
    return (
        f"https://www.sec.gov/Archives/edgar/data/{cik_path}/"
        f"{accession_nodash}/{accession_number}-index.htm"
    )


def _parse_size_bytes(size_text: str) -> int:
    digits = re.sub(r"[^\d]", "", size_text or "")
    return int(digits) if digits else 0


def find_primary_document_url(
    index_html: str,
    index_url: str,
    filing_type: str,
) -> Optional[str]:
    """
    Find the primary filing document (largest .htm/.html/.xml) from an index page.
    """
    table_html = index_html
    table_match = re.search(
        r'<table[^>]*class="tableFile"[^>]*summary="Document Format Files"[^>]*>'
        r"(.*?)</table>",
        index_html,
        re.DOTALL | re.IGNORECASE,
    )
    if table_match:
        table_html = table_match.group(1)
    else:
        table_match = re.search(
            r'<table[^>]*class="tableFile"[^>]*>(.*?)</table>',
            index_html,
            re.DOTALL | re.IGNORECASE,
        )
        if table_match:
            table_html = table_match.group(1)

    candidates: list[tuple[int, str]] = []
    filing_type_upper = filing_type.upper()

    for row in re.finditer(r"<tr[^>]*>(.*?)</tr>", table_html, re.DOTALL | re.IGNORECASE):
        row_html = row.group(1)
        href_match = re.search(
            r'href="([^"]+\.(?:htm|html|xml))"',
            row_html,
            re.IGNORECASE,
        )
        if not href_match:
            continue

        filename = href_match.group(1).split("/")[-1]
        lower_name = filename.lower()
        if "index" in lower_name or lower_name.endswith(".xsl"):
            continue
        if lower_name.startswith("r") and lower_name.endswith(".htm") and len(lower_name) < 8:
            # Skip tiny R1.htm style graphics when possible
            continue

        size = 0
        size_cells = re.findall(r"<td[^>]*>([^<]*)</td>", row_html, re.IGNORECASE)
        for cell in reversed(size_cells):
            if re.fullmatch(r"[\d,]+", cell.strip()):
                size = _parse_size_bytes(cell)
                break

        # Prefer documents that look like the main filing
        bonus = 0
        if filing_type_upper in lower_name:
            bonus = 1_000_000_000
        if lower_name.endswith(".xml") and "instance" not in lower_name:
            bonus -= 500_000

        candidates.append((size + bonus, filename))

    if not candidates:
        return None

    _, best_filename = max(candidates, key=lambda item: item[0])
    return urljoin(index_url, best_filename)


async def fetch_with_retry(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    url: str,
) -> str:
    """GET *url* with SEC rate limiting and exponential backoff retries."""
    last_error: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            await rate_limiter.acquire()
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            return response.text
        except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
            last_error = exc
            if attempt >= MAX_RETRIES - 1:
                break
            backoff = 2**attempt
            logger.warning(
                "Request failed (%s), retrying in %ss: %s",
                type(exc).__name__,
                backoff,
                url,
            )
            await asyncio.sleep(backoff)

    assert last_error is not None
    raise last_error


async def load_sec_ticker_map(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
) -> dict[str, str]:
    """Load CIK -> ticker mapping from SEC company_tickers.json."""
    global _ticker_by_cik
    if _ticker_by_cik:
        return _ticker_by_cik

    try:
        raw = await fetch_with_retry(client, rate_limiter, SEC_TICKERS_URL)
        data = json.loads(raw)
        mapping: dict[str, str] = {}
        for item in data.values():
            cik_str = str(item["cik_str"])
            ticker = str(item["ticker"]).upper()
            padded, unpadded = _cik_lookup_keys(cik_str)
            mapping[padded] = ticker
            mapping[unpadded] = ticker
        _ticker_by_cik = mapping
        logger.info("Loaded %d SEC ticker mappings", len(mapping))
    except Exception as exc:
        logger.warning("Could not load SEC ticker map: %s", exc)

    return _ticker_by_cik


async def resolve_ticker(
    session: Any,
    cik: str,
    company_name: str,
    ticker_map: dict[str, str],
) -> str:
    """Resolve ticker from companies table, SEC map, or CIK fallback."""
    padded, unpadded = _cik_lookup_keys(cik)

    for key in (padded, unpadded):
        result = await session.execute(
            select(Company.ticker).where(Company.cik_number == key).limit(1)
        )
        ticker = result.scalar_one_or_none()
        if ticker:
            return ticker.upper()

    for key in (padded, unpadded):
        if key in ticker_map:
            return ticker_map[key]

    # Last resort: derive placeholder from CIK (still satisfies NOT NULL)
    logger.warning(
        "No ticker found for CIK %s (%s); using CIK fallback",
        cik,
        company_name,
    )
    return f"CIK{unpadded}"


async def accession_exists(session: Any, accession_number: str) -> bool:
    result = await session.execute(
        select(Filing.id).where(Filing.accession_number == accession_number).limit(1)
    )
    return result.scalar_one_or_none() is not None


async def get_arq_pool() -> ArqRedis:
    global _arq_pool
    if _arq_pool is None:
        _arq_pool = await create_pool(RedisSettings.from_dsn(REDIS_URL))
    return _arq_pool


async def enqueue_filing_job(filing_id: UUID, ticker: str) -> None:
    """Enqueue a filing-processing job on the Redis arq queue."""
    pool = await get_arq_pool()
    await pool.enqueue_job(
        "process_filing",
        str(filing_id),
        ticker,
        _queue_name=FILING_PROCESSING_QUEUE,
    )


def log_new_filing(
    ticker: str,
    cik: str,
    filing_type: str,
    accession_number: str,
) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    message = (
        f"[{timestamp}] New filing detected | "
        f"ticker={ticker} | CIK={cik} | type={filing_type} | accession={accession_number}"
    )
    print(message)
    logger.info(message)


async def process_feed_entry(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    entry: EdgarFeedEntry,
    ticker_map: dict[str, str],
) -> tuple[Optional[IngestedFiling], str]:
    """
    Ingest one new filing if not already present.

    Returns (ingested_filing, status) where status is one of:
    ``ingested``, ``skipped``, or ``failed``.
    """
    async with AsyncSessionLocal() as session:
        try:
            if await accession_exists(session, entry.accession_number):
                logger.debug("Skipping existing accession %s", entry.accession_number)
                return None, "skipped"
        except SQLAlchemyError as exc:
            logger.error(
                "Database error checking accession %s: %s",
                entry.accession_number,
                exc,
            )
            return None, "failed"

        try:
            ticker = await resolve_ticker(
                session, entry.cik, entry.company_name, ticker_map
            )
            index_url = build_filing_index_url(entry.cik, entry.accession_number)
            index_html = await fetch_with_retry(client, rate_limiter, index_url)
            document_url = find_primary_document_url(
                index_html, index_url, entry.filing_type
            )
            if not document_url:
                logger.error(
                    "No primary document found for accession %s",
                    entry.accession_number,
                )
                return None, "failed"

            raw_text = await fetch_with_retry(client, rate_limiter, document_url)

            filing = Filing(
                ticker=ticker,
                filing_type=entry.filing_type,
                filed_at=entry.filed_at,
                accession_number=entry.accession_number,
                raw_text=raw_text,
                processing_status="pending",
            )
            session.add(filing)
            await session.commit()
            await session.refresh(filing)

            await enqueue_filing_job(filing.id, ticker)
            log_new_filing(ticker, entry.cik, entry.filing_type, entry.accession_number)

            return (
                IngestedFiling(
                    filing_id=filing.id,
                    accession_number=entry.accession_number,
                    ticker=ticker,
                    filing_type=entry.filing_type,
                    cik=entry.cik,
                ),
                "ingested",
            )

        except SQLAlchemyError as exc:
            await session.rollback()
            logger.error(
                "Database error saving filing %s: %s",
                entry.accession_number,
                exc,
            )
            return None, "failed"
        except Exception as exc:
            await session.rollback()
            logger.error(
                "Failed to process filing %s: %s",
                entry.accession_number,
                exc,
                exc_info=True,
            )
            return None, "failed"


async def fetch_feed_entries(
    client: httpx.AsyncClient,
    rate_limiter: SecRateLimiter,
    filing_type: str,
) -> list[EdgarFeedEntry]:
    url = ATOM_URL_TEMPLATE.format(filing_type=filing_type)
    try:
        xml_text = await fetch_with_retry(client, rate_limiter, url)
        return parse_atom_feed(xml_text)
    except Exception as exc:
        logger.error("Failed to fetch %s Atom feed: %s", filing_type, exc)
        return []


def _max_new_filings_limit() -> Optional[int]:
    """Optional cap for integration tests (env: RAZORFIN_POLL_MAX_NEW)."""
    raw = os.getenv("RAZORFIN_POLL_MAX_NEW", "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value > 0 else None


async def poll_once() -> PollCycleResult:
    """Run a single poll cycle across all filing types."""
    result = PollCycleResult()
    max_new = _max_new_filings_limit()
    rate_limiter = SecRateLimiter(MAX_REQUESTS_PER_SECOND)
    headers = {"User-Agent": SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}

    async with httpx.AsyncClient(headers=headers, timeout=60.0) as client:
        ticker_map = await load_sec_ticker_map(client, rate_limiter)
        seen_accessions: set[str] = set()
        all_entries: list[EdgarFeedEntry] = []

        for filing_type in FILING_TYPES:
            entries = await fetch_feed_entries(client, rate_limiter, filing_type)
            logger.info("Fetched %d entries from %s feed", len(entries), filing_type)
            for entry in entries:
                if entry.accession_number in seen_accessions:
                    continue
                seen_accessions.add(entry.accession_number)
                all_entries.append(entry)

        result.feed_entries_found = len(all_entries)
        logger.info("Processing %d unique filings from feeds", len(all_entries))

        for entry in all_entries:
            if max_new is not None and len(result.newly_ingested) >= max_new:
                logger.info(
                    "Reached RAZORFIN_POLL_MAX_NEW=%d; stopping cycle early",
                    max_new,
                )
                break

            ingested, status = await process_feed_entry(
                client, rate_limiter, entry, ticker_map
            )
            if status == "skipped":
                result.skipped_existing += 1
            elif status == "failed":
                result.failed += 1
            elif ingested is not None:
                result.newly_ingested.append(ingested)

    return result


def print_poll_summary(result: PollCycleResult) -> None:
    """Print a human-readable summary of a poll cycle."""
    print("\n" + "=" * 60)
    print("EDGAR poll cycle complete")
    print("=" * 60)
    print(f"  Feed entries found:  {result.feed_entries_found}")
    print(f"  Skipped (existing):  {result.skipped_existing}")
    print(f"  Newly ingested:      {len(result.newly_ingested)}")
    print(f"  Failed:              {result.failed}")

    if result.newly_ingested:
        print("\n  New filings:")
        for filing in result.newly_ingested:
            print(
                f"    - {filing.ticker} | {filing.filing_type} | "
                f"CIK {filing.cik} | {filing.accession_number}"
            )
    else:
        print("\n  No new filings ingested this cycle.")
    print("=" * 60 + "\n")


async def shutdown_clients() -> None:
    """Close Redis pool and database engine."""
    global _arq_pool
    if _arq_pool is not None:
        await _arq_pool.aclose()
        _arq_pool = None
    await engine.dispose()


async def run_once() -> PollCycleResult:
    """Run a single poll cycle, print summary, and shut down clients."""
    result = await poll_once()
    print_poll_summary(result)
    await shutdown_clients()
    return result


async def run_poller() -> None:
    """Poll EDGAR feeds every five minutes until interrupted."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    logger.info("Starting EDGAR poller (interval=%ss)", POLL_INTERVAL_SECONDS)

    try:
        while True:
            cycle_start = datetime.now(timezone.utc)
            logger.info("Poll cycle started at %s", cycle_start.isoformat())
            try:
                result = await poll_once()
                print_poll_summary(result)
            except Exception as exc:
                logger.exception("Poll cycle error: %s", exc)
            logger.info(
                "Poll cycle finished; sleeping %ss",
                POLL_INTERVAL_SECONDS,
            )
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
    finally:
        await shutdown_clients()


def main() -> None:
    """Entry point: python -m backend.workers.edgar.poller [--once]"""
    parser = argparse.ArgumentParser(description="RazorFin SEC EDGAR filing poller")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single poll cycle, print results, and exit",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    try:
        if args.once:
            asyncio.run(run_once())
        else:
            asyncio.run(run_poller())
    except KeyboardInterrupt:
        print("\nEDGAR poller stopped.")
        sys.exit(0)


if __name__ == "__main__":
    main()
