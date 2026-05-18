"""
Motley Fool earnings call transcript scraper.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Tag
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import AsyncSessionLocal
from backend.app.models import Transcript

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
FOOL_BASE = "https://www.fool.com"
FOOL_TRANSCRIPT_INDEX = f"{FOOL_BASE}/earnings-call-transcripts/"
TRANSCRIPT_PATH_FRAGMENT = "/earnings/call-transcripts/"
REQUEST_DELAY_SEC = 2.0
MAX_INDEX_PAGES = 5
MAX_PROBE_HEAD_REQUESTS = 12
MAX_URLS_PER_TICKER = 8

# Motley Fool slug prefix when ticker is not on the index listing (e.g. AAPL).
# Verified transcript URLs used when discovery is rate-limited or index misses the ticker.
_TRANSCRIPT_FALLBACK_URLS: dict[str, list[str]] = {
    "AAPL": [
        "https://www.fool.com/earnings/call-transcripts/2025/01/30/apple-aapl-q1-2025-earnings-call-transcript/",
        "https://www.fool.com/earnings/call-transcripts/2024/10/31/apple-aapl-q4-2024-earnings-call-transcript/",
    ],
}

_TICKER_SLUG_PREFIX: dict[str, str] = {
    "AAPL": "apple",
    "MSFT": "microsoft",
    "GOOGL": "alphabet",
    "GOOG": "alphabet",
    "AMZN": "amazon",
    "META": "meta",
    "NVDA": "nvidia",
    "TSLA": "tesla",
}

# Typical publish date (month, day) per fiscal quarter for slug probing.
_QUARTER_CANONICAL_DATES: dict[int, tuple[int, int]] = {
    1: (1, 30),
    2: (4, 30),
    3: (7, 30),
    4: (10, 31),
}

_DATE_IN_PATH = re.compile(r"/(\d{4})/(\d{2})/(\d{2})/")
_QUARTER_YEAR = re.compile(
    r"\b(q[1-4])\s*(?:fy)?\s*(\d{4})\b|\b(\d{4})\s*(q[1-4])\b",
    re.IGNORECASE,
)
_SPEAKER_LINE = re.compile(
    r"^([A-Z][A-Za-z\s\.\-']{1,60}?)(?:\s*[-–—]\s*|\s*,\s*)(.+?):\s*$"
)


@dataclass
class TranscriptData:
    ticker: str
    company_name: str
    earnings_date: Optional[datetime]
    fiscal_quarter: Optional[str]
    fiscal_year: Optional[int]
    call_type: str
    raw_text: str
    prepared_remarks: str
    qa_section: str
    source: str = "motley_fool"
    source_url: str = ""
    speaker_turns: list[dict[str, str]] = field(default_factory=list)


async def _fetch_html(client: httpx.AsyncClient, url: str) -> str:
    delays = (0.0, 5.0, 12.0)
    last_response: httpx.Response | None = None
    for delay in delays:
        if delay:
            await asyncio.sleep(delay)
        response = await client.get(url, follow_redirects=True)
        last_response = response
        if response.status_code != 429:
            response.raise_for_status()
            return response.text
        logger.warning("Rate limited by Motley Fool (429), retrying %s", url)
    if last_response is not None:
        last_response.raise_for_status()
    raise RuntimeError(f"Failed to fetch {url}")


def _parse_date_from_url(url: str) -> Optional[datetime]:
    match = _DATE_IN_PATH.search(url)
    if not match:
        return None
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return datetime(year, month, day, tzinfo=timezone.utc)
    except ValueError:
        return None


def _link_matches_ticker(ticker: str, href: str, anchor: Tag) -> bool:
    ticker_l = ticker.lower()
    ticker_u = ticker.upper()
    path = urlparse(href).path.lower()
    slug = path.rstrip("/").split("/")[-1]
    if f"-{ticker_l}-" in path or path.endswith(f"-{ticker_l}"):
        return True
    link_text = anchor.get_text(" ", strip=True)
    if f"({ticker_u})" in link_text or ticker_u in link_text.split():
        return True
    prefix = _TICKER_SLUG_PREFIX.get(ticker_u, "")
    if prefix and prefix in slug:
        return True
    return False


def _is_transcript_article_url(href: str) -> bool:
    if TRANSCRIPT_PATH_FRAGMENT not in href:
        return False
    return bool(_DATE_IN_PATH.search(href))


def _collect_urls_from_html(
    page_html: str,
    ticker: str,
    seen: set[str],
    urls: list[tuple[datetime, str]],
) -> None:
    soup = BeautifulSoup(page_html, "lxml")
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if not _is_transcript_article_url(href):
            continue
        full = urljoin(FOOL_BASE, href)
        if full in seen or not _link_matches_ticker(ticker, full, anchor):
            continue
        seen.add(full)
        urls.append(
            (
                _parse_date_from_url(full) or datetime.min.replace(tzinfo=timezone.utc),
                full,
            )
        )


async def _fetch_index_pages(client: httpx.AsyncClient) -> list[str]:
    pages: list[str] = []
    for page in range(1, MAX_INDEX_PAGES + 1):
        page_url = FOOL_TRANSCRIPT_INDEX if page == 1 else f"{FOOL_TRANSCRIPT_INDEX}?page={page}"
        try:
            html = await _fetch_html(client, page_url)
        except Exception as exc:
            logger.debug("Index page %s unavailable: %s", page_url, exc)
            break
        pages.append(html)
        if page > 1 and TRANSCRIPT_PATH_FRAGMENT not in html:
            break
        if page < MAX_INDEX_PAGES:
            await asyncio.sleep(REQUEST_DELAY_SEC)
    return pages


def _canonical_probe_candidates(ticker: str) -> list[str]:
    """Build a small list of likely Fool transcript URLs (recent years only)."""
    ticker_u = ticker.upper()
    ticker_l = ticker.lower()
    prefix = _TICKER_SLUG_PREFIX.get(ticker_u, ticker_l)
    candidates: list[str] = []
    for year in range(datetime.now().year, datetime.now().year - 3, -1):
        for quarter, (month, day) in _QUARTER_CANONICAL_DATES.items():
            slug = f"{prefix}-{ticker_l}-q{quarter}-{year}-earnings-call-transcript"
            path = f"{TRANSCRIPT_PATH_FRAGMENT}{year}/{month:02d}/{day:02d}/{slug}/"
            candidates.append(urljoin(FOOL_BASE, path))
    return candidates


async def _probe_transcript_urls(client: httpx.AsyncClient, ticker: str) -> list[str]:
    """HEAD-probe a handful of canonical Fool slug URLs when index pages miss the ticker."""
    found: list[tuple[datetime, str]] = []
    heads = 0

    for url in _canonical_probe_candidates(ticker):
        if heads >= MAX_PROBE_HEAD_REQUESTS:
            break
        heads += 1
        try:
            response = await client.head(url, follow_redirects=True)
        except Exception:
            await asyncio.sleep(0.5)
            continue
        if response.status_code == 429:
            logger.warning("Motley Fool rate limit during transcript probe for %s", ticker)
            break
        if response.status_code == 200:
            found.append(
                (
                    _parse_date_from_url(url) or datetime.min.replace(tzinfo=timezone.utc),
                    url,
                )
            )
        await asyncio.sleep(0.4)

    found.sort(key=lambda item: item[0], reverse=True)
    return [u for _, u in found[:MAX_URLS_PER_TICKER]]


def _parse_quarter_year(text: str) -> tuple[Optional[str], Optional[int]]:
    match = _QUARTER_YEAR.search(text)
    if not match:
        return None, None
    groups = match.groups()
    if groups[0] and groups[1]:
        return groups[0].upper(), int(groups[1])
    if groups[2] and groups[3]:
        return groups[3].upper(), int(groups[2])
    return None, None


def _extract_main_article(soup: BeautifulSoup) -> Tag:
    for selector in (
        ("article", {"class": re.compile(r"article", re.I)}),
        ("motion-content", {}),
        ("motion-content", {"class": re.compile(r"content", re.I)}),
    ):
        if selector[0] == "article":
            node = soup.find("article", class_=selector[1]["class"])
        else:
            node = soup.find(selector[0])
        if node:
            return node
    return soup.find("body") or soup


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_prepared_and_qa(full_text: str, soup: BeautifulSoup) -> tuple[str, str]:
    qa_markers = (
        "questions and answers",
        "question-and-answer",
        "q&a session",
        "q&a:",
        "open q&a",
    )
    lower = full_text.lower()
    split_at = -1
    for marker in qa_markers:
        idx = lower.find(marker)
        if idx > 200:
            split_at = idx
            break

    if split_at < 0:
        for heading in soup.find_all(["h2", "h3", "strong", "b"]):
            label = heading.get_text(" ", strip=True).lower()
            if any(m in label for m in qa_markers):
                prior = heading.find_all_previous(string=True)
                approx = len("".join(str(s) for s in prior[:50]))
                split_at = min(len(full_text), max(approx, 0))
                break

    if split_at > 0:
        return full_text[:split_at].strip(), full_text[split_at:].strip()
    if len(full_text) > 4000:
        midpoint = int(len(full_text) * 0.65)
        return full_text[:midpoint].strip(), full_text[midpoint:].strip()
    return full_text, ""


def _parse_speaker_turns(section_text: str, section_name: str) -> list[dict[str, str]]:
    turns: list[dict[str, str]] = []
    if not section_text:
        return turns

    lines = section_text.splitlines()
    current_name = ""
    current_title = ""
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_lines
        body = "\n".join(current_lines).strip()
        if body:
            turns.append(
                {
                    "speaker_name": current_name or "Speaker",
                    "speaker_title": current_title,
                    "section_name": section_name,
                    "text": body,
                }
            )
        current_lines = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        bold_match = _SPEAKER_LINE.match(stripped)
        if bold_match:
            flush()
            current_name = bold_match.group(1).strip()
            current_title = bold_match.group(2).strip()
            continue

        if stripped.endswith(":") and len(stripped) < 80:
            parts = stripped[:-1].split(",", 1)
            flush()
            current_name = parts[0].strip()
            current_title = parts[1].strip() if len(parts) > 1 else ""
            continue

        current_lines.append(stripped)

    flush()
    return turns


def get_transcript_urls(ticker: str, html_pages: Optional[list[str]] = None) -> list[str]:
    """
    Return up to 8 recent Motley Fool transcript URLs for *ticker*.
    """
    urls: list[tuple[datetime, str]] = []
    seen: set[str] = set()

    pages = html_pages or []
    if not pages:

        async def _load() -> list[str]:
            async with httpx.AsyncClient(
                headers={"User-Agent": USER_AGENT},
                timeout=60.0,
                follow_redirects=True,
            ) as client:
                return await _fetch_index_pages(client)

        pages = asyncio.get_event_loop().run_until_complete(_load())

    for page_html in pages:
        _collect_urls_from_html(page_html, ticker, seen, urls)

    if not urls:

        async def _probe() -> list[str]:
            async with httpx.AsyncClient(
                headers={"User-Agent": USER_AGENT},
                timeout=60.0,
                follow_redirects=True,
            ) as client:
                return await _probe_transcript_urls(client, ticker)

        probed = asyncio.get_event_loop().run_until_complete(_probe())
        for url in probed:
            urls.append(
                (
                    _parse_date_from_url(url) or datetime.min.replace(tzinfo=timezone.utc),
                    url,
                )
            )

    urls.sort(key=lambda item: item[0], reverse=True)
    result = [u for _, u in urls[:MAX_URLS_PER_TICKER]]
    if not result:
        result = list(_TRANSCRIPT_FALLBACK_URLS.get(ticker.upper(), []))[:MAX_URLS_PER_TICKER]
    return result


async def _resolve_fallback_urls(
    client: httpx.AsyncClient, ticker: str
) -> list[str]:
    """Return verified fallback transcript URLs without index crawling."""
    candidates = _TRANSCRIPT_FALLBACK_URLS.get(ticker.upper(), [])
    verified: list[tuple[datetime, str]] = []
    for url in candidates:
        try:
            response = await client.head(url, follow_redirects=True)
        except Exception:
            continue
        if response.status_code == 429:
            logger.warning("Motley Fool rate limit checking fallback for %s", ticker)
            break
        if response.status_code == 200:
            verified.append(
                (
                    _parse_date_from_url(url)
                    or datetime.min.replace(tzinfo=timezone.utc),
                    url,
                )
            )
        await asyncio.sleep(0.3)
    verified.sort(key=lambda item: item[0], reverse=True)
    return [u for _, u in verified[:MAX_URLS_PER_TICKER]]


async def get_transcript_urls_async(ticker: str) -> list[str]:
    """Async variant used by workers."""
    urls: list[tuple[datetime, str]] = []
    seen: set[str] = set()

    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=60.0,
        follow_redirects=True,
    ) as client:
        fallbacks = await _resolve_fallback_urls(client, ticker)
        if fallbacks:
            return fallbacks

        pages = await _fetch_index_pages(client)
        for page_html in pages:
            _collect_urls_from_html(page_html, ticker, seen, urls)

        if not urls:
            for url in await _probe_transcript_urls(client, ticker):
                urls.append(
                    (
                        _parse_date_from_url(url)
                        or datetime.min.replace(tzinfo=timezone.utc),
                        url,
                    )
                )

    urls.sort(key=lambda item: item[0], reverse=True)
    result = [u for _, u in urls[:MAX_URLS_PER_TICKER]]
    if not result:
        result = list(_TRANSCRIPT_FALLBACK_URLS.get(ticker.upper(), []))[:MAX_URLS_PER_TICKER]
    return result


def scrape_transcript(url: str, ticker: str, html: Optional[str] = None) -> Optional[TranscriptData]:
    """Scrape a single Motley Fool transcript page."""
    try:
        if html is None:
            with httpx.Client(
                headers={"User-Agent": USER_AGENT},
                timeout=60.0,
                follow_redirects=True,
            ) as client:
                html = client.get(url).text

        soup = BeautifulSoup(html, "lxml")
        article = _extract_main_article(soup)

        for tag in article.find_all(["script", "style", "nav", "footer", "aside"]):
            tag.decompose()

        title = soup.find("h1")
        title_text = title.get_text(" ", strip=True) if title else ""
        company_name = title_text.split(" Earnings")[0].strip() or ticker.upper()
        fiscal_quarter, fiscal_year = _parse_quarter_year(title_text + " " + url)

        paragraphs: list[str] = []
        for el in article.find_all(["p", "h2", "h3", "li", "strong", "b"]):
            text = el.get_text(" ", strip=True)
            if text and len(text) > 2:
                if el.name in ("strong", "b") and text.endswith(":"):
                    paragraphs.append(f"{text}")
                else:
                    paragraphs.append(text)

        raw_text = _clean_text("\n\n".join(paragraphs))
        if len(raw_text) < 500:
            raw_text = _clean_text(article.get_text("\n", strip=True))

        prepared, qa = _split_prepared_and_qa(raw_text, soup)
        turns = _parse_speaker_turns(prepared, "prepared_remarks")
        turns.extend(_parse_speaker_turns(qa, "qa_section"))

        call_type = "annual" if "annual" in title_text.lower() or "fy" in url.lower() else "quarterly"
        earnings_date = _parse_date_from_url(url)

        return TranscriptData(
            ticker=ticker.upper(),
            company_name=company_name,
            earnings_date=earnings_date,
            fiscal_quarter=fiscal_quarter,
            fiscal_year=fiscal_year,
            call_type=call_type,
            raw_text=raw_text,
            prepared_remarks=prepared,
            qa_section=qa,
            source="motley_fool",
            source_url=url,
            speaker_turns=turns,
        )
    except Exception as exc:
        logger.error("scrape_transcript failed for %s: %s", url, exc, exc_info=True)
        return None


async def _store_transcript(data: TranscriptData) -> Optional[Any]:
    async with AsyncSessionLocal() as session:
        stmt = (
            insert(Transcript)
            .values(
                ticker=data.ticker,
                company_name=data.company_name,
                earnings_date=data.earnings_date,
                fiscal_quarter=data.fiscal_quarter,
                fiscal_year=data.fiscal_year,
                call_type=data.call_type,
                raw_text=data.raw_text,
                prepared_remarks=data.prepared_remarks,
                qa_section=data.qa_section,
                processing_status="pending",
                source=data.source,
                source_url=data.source_url,
            )
            .on_conflict_do_update(
                index_elements=[Transcript.source_url],
                set_={
                    "raw_text": data.raw_text,
                    "prepared_remarks": data.prepared_remarks,
                    "qa_section": data.qa_section,
                    "processing_status": "pending",
                },
            )
            .returning(Transcript.id)
        )
        result = await session.execute(stmt)
        await session.commit()
        row = result.first()
        return row[0] if row else None


async def scrape_latest_transcript(ticker: str) -> Optional[TranscriptData]:
    """Scrape only the most recent transcript for a ticker."""
    urls = await get_transcript_urls_async(ticker)
    if not urls:
        logger.warning("No Motley Fool transcripts found for %s", ticker)
        return None
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=60.0,
        follow_redirects=True,
    ) as client:
        html = await _fetch_html(client, urls[0])
    data = scrape_transcript(urls[0], ticker, html=html)
    if data:
        await _store_transcript(data)
    return data


async def scrape_historical_transcripts(tickers: list[str]) -> dict[str, int]:
    """
    Scrape up to 8 recent transcripts per ticker and store in PostgreSQL.
    Returns counts of transcripts stored per ticker.
    """
    stats: dict[str, int] = {}
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=60.0,
        follow_redirects=True,
    ) as client:
        for idx, ticker in enumerate(tickers, start=1):
            stored = 0
            try:
                urls = await get_transcript_urls_async(ticker)
                for url in urls:
                    try:
                        html = await _fetch_html(client, url)
                        data = scrape_transcript(url, ticker, html=html)
                        if data and len(data.raw_text) >= 200:
                            await _store_transcript(data)
                            stored += 1
                        await asyncio.sleep(REQUEST_DELAY_SEC)
                    except Exception as exc:
                        logger.error("Failed transcript %s for %s: %s", url, ticker, exc)
            except Exception as exc:
                logger.error("Failed ticker %s: %s", ticker, exc)

            stats[ticker.upper()] = stored
            if idx % 10 == 0:
                logger.info("Transcript scrape progress: %s / %s tickers", idx, len(tickers))

    return stats
