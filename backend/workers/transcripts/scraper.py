"""
SEC EDGAR 8-K exhibit scraper for earnings call transcripts (EX-99 / EX-99.1).
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote, urljoin
from uuid import UUID

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import AsyncSessionLocal
from backend.app.models import Transcript
from backend.workers.edgar.poller import SEC_USER_AGENT, SecRateLimiter, fetch_with_retry
from backend.workers.edgar.seed_historical_docs import (
    build_document_url,
    build_filing_index_json_url,
    find_primary_document_from_index,
    normalize_accession,
    parse_filed_at,
)

logger = logging.getLogger(__name__)

EFTS_BASE = "https://efts.sec.gov/LATEST/search-index"
BROWSE_EDGAR_BASE = "https://www.sec.gov/cgi-bin/browse-edgar"
EDGAR_SLEEP_SEC = 0.5
EFTS_PAGE_SIZE = 100
MAX_EFTS_OFFSET = 200
YEARS_LOOKBACK = 2
MIN_TRANSCRIPT_CHARS = 800

_EXHIBIT_ROW = re.compile(r"ex[-\s]?99(?:\.\d+)?", re.I)
_EXHIBIT_FILENAME = re.compile(
    r"(earnings|transcript|prepared|remarks|call|conference)",
    re.I,
)
_QA_MARKERS = (
    "questions and answers",
    "question-and-answer",
    "q&a session",
    "q&a:",
    "open q&a",
    "operator",
)
_QUARTER_YEAR = re.compile(
    r"\b(q[1-4])\s*(?:fy)?\s*(\d{4})\b|\b(\d{4})\s*(q[1-4])\b",
    re.I,
)
_SPEAKER_COLON = re.compile(
    r"^([A-Z][A-Za-z\s\.\-']{1,80}?)\s*:\s*(.*)$"
)
_SPEAKER_DASH = re.compile(
    r"^([A-Z][A-Za-z\s\.\-']{1,60}?)(?:\s*[-–—]\s*|\s*,\s*)(.+?):\s*$"
)
_SPEAKER_ALL_CAPS = re.compile(
    r"^([A-Z][A-Z\s\.\-']{2,50})\s*:\s*(.*)$"
)
_EXEC_TITLE = re.compile(
    r"^(?:.*\b)?(CEO|CFO|COO|CTO|Chief Executive Officer|Chief Financial Officer|"
    r"President|Vice President|VP|Chairman|Director)\b.*$",
    re.I,
)


@dataclass(frozen=True, slots=True)
class Efts8KFiling:
    accession_number: str
    accession_dashed: str
    filed_at: Optional[datetime]
    cik: str
    hit_id: str = ""


@dataclass(frozen=True, slots=True)
class ExhibitRef:
    accession_number: str
    accession_dashed: str
    filed_at: Optional[datetime]
    exhibit_label: str
    document_url: str
    filename: str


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
    source: str = "sec_edgar"
    source_url: str = ""
    accession_number: str = ""
    speaker_turns: list[dict[str, str]] = field(default_factory=list)


class EdgarClient:
    def __init__(self) -> None:
        self._limiter = SecRateLimiter(max_per_second=2.0)
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> EdgarClient:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": SEC_USER_AGENT},
            timeout=120.0,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._client:
            await self._client.aclose()

    async def get_text(self, url: str) -> str:
        assert self._client is not None
        text = await fetch_with_retry(self._client, self._limiter, url)
        await asyncio.sleep(EDGAR_SLEEP_SEC)
        return text

    async def get_json(self, url: str) -> dict[str, Any]:
        assert self._client is not None
        await self._limiter.acquire()
        response = await self._client.get(url, follow_redirects=True)
        await asyncio.sleep(EDGAR_SLEEP_SEC)
        response.raise_for_status()
        return response.json()


def _date_window() -> tuple[str, str]:
    end_dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    start_dt = (
        datetime.now(timezone.utc) - timedelta(days=365 * YEARS_LOOKBACK)
    ).strftime("%Y-%m-%d")
    return start_dt, end_dt


def build_efts_earnings_call_url(
    company_name: str,
    *,
    start_dt: str,
    end_dt: str,
    from_offset: int = 0,
) -> str:
    q = '"earnings call"'
    return (
        f"{EFTS_BASE}?q={quote(q)}"
        f"&dateRange=custom"
        f"&startdt={start_dt}"
        f"&enddt={end_dt}"
        f"&forms=8-K"
        f"&entity={quote(company_name)}"
        f"&from={from_offset}"
        f"&size={EFTS_PAGE_SIZE}"
    )


def build_efts_transcript_url(
    company_name: str,
    *,
    start_dt: str,
    end_dt: str,
    from_offset: int = 0,
) -> str:
    q = '"transcript" OR "prepared remarks"'
    return (
        f"{EFTS_BASE}?q={quote(q)}"
        f"&forms=8-K"
        f"&dateRange=custom"
        f"&startdt={start_dt}"
        f"&enddt={end_dt}"
        f"&entity={quote(company_name)}"
        f"&from={from_offset}"
        f"&size={EFTS_PAGE_SIZE}"
    )


def _parse_efts_8k_hits(hits: list[dict[str, Any]], cik: str) -> list[Efts8KFiling]:
    cik_digits = "".join(ch for ch in cik if ch.isdigit()).lstrip("0") or "0"
    best: dict[str, Efts8KFiling] = {}

    for hit in hits:
        source = hit.get("_source") or {}
        form = str(source.get("form") or "").upper()
        if not form.startswith("8-K"):
            continue

        hit_ciks = source.get("ciks") or []
        if hit_ciks and cik_digits not in {
            "".join(ch for ch in str(c) if ch.isdigit()).lstrip("0") or "0"
            for c in hit_ciks
        }:
            continue

        adsh = str(source.get("adsh") or "").strip()
        if not adsh:
            continue

        accession_nodash = normalize_accession(adsh)
        filed_at = parse_filed_at(str(source.get("file_date") or ""))
        hit_id = str(hit.get("_id") or "")

        prev = best.get(accession_nodash)
        if prev is None or (filed_at and (prev.filed_at is None or filed_at > prev.filed_at)):
            best[accession_nodash] = Efts8KFiling(
                accession_number=accession_nodash,
                accession_dashed=adsh if "-" in adsh else accession_nodash,
                filed_at=filed_at,
                cik=cik,
                hit_id=hit_id,
            )

    return list(best.values())


async def _fetch_efts_pages(
    client: EdgarClient,
    url_builder: Any,
    company_name: str,
) -> list[dict[str, Any]]:
    start_dt, end_dt = _date_window()
    all_hits: list[dict[str, Any]] = []
    offset = 0
    total: Optional[int] = None

    while True:
        url = url_builder(
            company_name,
            start_dt=start_dt,
            end_dt=end_dt,
            from_offset=offset,
        )
        try:
            payload = await client.get_json(url)
        except Exception as exc:
            logger.warning("EFTS search failed for %s: %s", company_name, exc)
            break

        hits_block = payload.get("hits") or {}
        if total is None:
            total_meta = hits_block.get("total") or {}
            total = int(total_meta.get("value") or 0)

        page_hits = hits_block.get("hits") or []
        if not page_hits:
            break

        all_hits.extend(page_hits)
        offset += len(page_hits)
        if offset >= total or len(page_hits) < EFTS_PAGE_SIZE:
            break
        if offset >= MAX_EFTS_OFFSET:
            break

    return all_hits


async def find_earnings_8k_filings(
    client: EdgarClient,
    *,
    company_name: str,
    cik: str,
) -> list[Efts8KFiling]:
    """EFTS search for earnings-call and transcript-related 8-K filings."""
    filings: dict[str, Efts8KFiling] = {}

    for url_builder in (build_efts_earnings_call_url, build_efts_transcript_url):
        hits = await _fetch_efts_pages(client, url_builder, company_name)
        for filing in _parse_efts_8k_hits(hits, cik):
            filings[filing.accession_number] = filing

    ranked = sorted(
        filings.values(),
        key=lambda f: f.filed_at or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return ranked


def build_browse_8k_url(cik: str) -> str:
    cik_param = "".join(ch for ch in cik if ch.isdigit()).lstrip("0") or "0"
    return (
        f"{BROWSE_EDGAR_BASE}?action=getcompany"
        f"&CIK={quote(cik_param)}"
        f"&type=8-K"
        f"&dateb=&owner=include"
        f"&count=40"
        f"&search_text="
    )


def _row_is_exhibit(row_text: str, href: str) -> bool:
    combined = f"{row_text} {href}".lower()
    if _EXHIBIT_ROW.search(combined):
        return True
    if "ex-99" in combined and _EXHIBIT_FILENAME.search(combined):
        return True
    return bool(_EXHIBIT_FILENAME.search(href))


def find_exhibits_on_index_html(
    index_html: str,
    page_url: str,
    filing: Efts8KFiling,
) -> list[ExhibitRef]:
    soup = BeautifulSoup(index_html, "html.parser")
    exhibits: list[ExhibitRef] = []
    seen: set[str] = set()

    for tr in soup.find_all("tr"):
        row_text = tr.get_text(" ", strip=True)
        for link in tr.find_all("a", href=True):
            href = str(link["href"]).strip()
            lower = href.lower()
            if not lower.endswith((".htm", ".html", ".txt")):
                continue
            if not _row_is_exhibit(row_text, href):
                continue
            full_url = urljoin(page_url, href)
            if full_url in seen:
                continue
            seen.add(full_url)
            label = row_text[:120] if row_text else link.get_text(strip=True)
            exhibits.append(
                ExhibitRef(
                    accession_number=filing.accession_number,
                    accession_dashed=filing.accession_dashed,
                    filed_at=filing.filed_at,
                    exhibit_label=label,
                    document_url=full_url,
                    filename=href.split("/")[-1],
                )
            )

    return exhibits


def build_index_htm_url(cik: str, accession_number: str, accession_dashed: str) -> str:
    from backend.workers.edgar.poller import _normalize_cik

    cik_path = _normalize_cik(cik)
    accession_nodash = normalize_accession(accession_number)
    dashed = accession_dashed if "-" in accession_dashed else accession_nodash
    if len(dashed) == 18 and dashed[10] == "-":
        index_name = f"{dashed}-index.htm"
    else:
        index_name = f"{accession_nodash}-index.htm"
    return (
        f"https://www.sec.gov/Archives/edgar/data/{cik_path}/"
        f"{accession_nodash}/{index_name}"
    )


async def fetch_filing_index_html(
    client: EdgarClient,
    cik: str,
    filing: Efts8KFiling,
) -> tuple[str, str]:
    """Return (index_html, index_page_url)."""
    index_htm = build_index_htm_url(
        cik, filing.accession_number, filing.accession_dashed
    )
    try:
        html = await client.get_text(index_htm)
        if html and len(html) > 200:
            return html, index_htm
    except Exception:
        pass

    index_json_url = build_filing_index_json_url(cik, filing.accession_number)
    try:
        index_payload = await client.get_json(index_json_url)
        doc_url = find_primary_document_from_index(
            index_payload, cik, filing.accession_number, "8-K"
        )
        if doc_url:
            html = await client.get_text(doc_url)
            return html, doc_url
    except Exception:
        pass

    browse_url = build_browse_8k_url(cik)
    browse_html = await client.get_text(browse_url)
    soup = BeautifulSoup(browse_html, "html.parser")
    acc_nodash = normalize_accession(filing.accession_number)
    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        if acc_nodash not in href.replace("-", ""):
            continue
        if "index" not in href.lower():
            continue
        index_url = urljoin("https://www.sec.gov", href)
        return await client.get_text(index_url), index_url

    raise RuntimeError(f"Could not resolve index for {filing.accession_number}")


def _looks_like_html(content: str) -> bool:
    sample = content.lstrip()[:2000].lower()
    return "<html" in sample or "<body" in sample or "<table" in sample


def extract_document_text(content: str) -> str:
    if _looks_like_html(content):
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return soup.get_text(separator="\n", strip=True)
    return content


def clean_transcript_text(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if len(stripped) < 15:
            continue
        if re.fullmatch(r"[\d\-\.\s]+", stripped):
            continue
        lines.append(stripped)
    return "\n".join(lines).strip()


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


def _split_prepared_and_qa(full_text: str) -> tuple[str, str, int]:
    lower = full_text.lower()
    split_at = -1
    for marker in _QA_MARKERS:
        idx = lower.find(marker)
        if idx > 300:
            split_at = idx
            break

    if split_at > 0:
        return full_text[:split_at].strip(), full_text[split_at:].strip(), split_at
    if len(full_text) > 5000:
        midpoint = int(len(full_text) * 0.6)
        return full_text[:midpoint].strip(), full_text[midpoint:].strip(), midpoint
    return full_text, "", len(full_text)


def _is_speaker_line(line: str) -> Optional[tuple[str, str, str]]:
    stripped = line.strip()
    if not stripped or len(stripped) > 200:
        return None

    for pattern in (_SPEAKER_COLON, _SPEAKER_DASH, _SPEAKER_ALL_CAPS):
        match = pattern.match(stripped)
        if match:
            name = match.group(1).strip()
            title = ""
            if pattern is _SPEAKER_DASH and match.lastindex and match.lastindex >= 2:
                title = match.group(2).strip()
            return name, title, ""

    if stripped.endswith(":") and len(stripped) < 100:
        body = stripped[:-1]
        if "," in body:
            name, title = body.split(",", 1)
            return name.strip(), title.strip(), ""
        return body.strip(), "", ""

    if _EXEC_TITLE.match(stripped) and not stripped.endswith("."):
        return stripped, "", ""

    return None


def parse_speaker_turns(full_text: str, qa_split_at: int) -> list[dict[str, str]]:
    turns: list[dict[str, str]] = []
    pos = 0
    current_name = ""
    current_title = ""
    current_lines: list[str] = []
    current_section = "prepared_remarks"

    def flush() -> None:
        nonlocal current_lines
        body = "\n".join(current_lines).strip()
        if body:
            turns.append(
                {
                    "speaker_name": current_name or "Speaker",
                    "speaker_title": current_title,
                    "section_name": current_section,
                    "text": body,
                }
            )
        current_lines = []

    for line in full_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        line_start = pos
        pos += len(line) + 1
        if qa_split_at > 0 and line_start >= qa_split_at:
            current_section = "qa"

        speaker = _is_speaker_line(stripped)
        if speaker:
            flush()
            current_name, current_title, _ = speaker
            continue

        current_lines.append(stripped)

    flush()
    return turns


def parse_exhibit_transcript(
    exhibit: ExhibitRef,
    *,
    ticker: str,
    company_name: str,
    raw_content: str,
) -> Optional[TranscriptData]:
    extracted = extract_document_text(raw_content)
    cleaned = clean_transcript_text(extracted)
    if len(cleaned) < MIN_TRANSCRIPT_CHARS:
        return None

    meta_blob = f"{exhibit.filename} {exhibit.exhibit_label}"
    fiscal_quarter, fiscal_year = _parse_quarter_year(meta_blob)
    prepared, qa, split_at = _split_prepared_and_qa(cleaned)
    turns = parse_speaker_turns(cleaned, split_at)

    return TranscriptData(
        ticker=ticker.upper(),
        company_name=company_name,
        earnings_date=exhibit.filed_at,
        fiscal_quarter=fiscal_quarter,
        fiscal_year=fiscal_year,
        call_type="quarterly",
        raw_text=cleaned,
        prepared_remarks=prepared,
        qa_section=qa,
        source="sec_edgar",
        source_url=exhibit.document_url,
        accession_number=exhibit.accession_number,
        speaker_turns=turns,
    )


async def transcript_exists(
    *,
    source_url: Optional[str] = None,
    accession_number: Optional[str] = None,
) -> bool:
    async with AsyncSessionLocal() as session:
        if source_url:
            row = await session.scalar(
                select(Transcript.id).where(Transcript.source_url == source_url)
            )
            if row:
                return True
        if accession_number:
            row = await session.scalar(
                select(Transcript.id).where(
                    Transcript.accession_number == accession_number
                )
            )
            if row:
                return True
    return False


async def store_transcript(data: TranscriptData) -> Optional[UUID]:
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
                accession_number=data.accession_number or None,
                speaker_turns=data.speaker_turns or None,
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
                    "speaker_turns": data.speaker_turns or None,
                    "accession_number": data.accession_number or None,
                    "processing_status": "pending",
                },
            )
            .returning(Transcript.id)
        )
        result = await session.execute(stmt)
        await session.commit()
        row = result.first()
        return row[0] if row else None


async def discover_exhibits_for_company(
    client: EdgarClient,
    *,
    ticker: str,
    company_name: str,
    cik: str,
    max_filings: int = 20,
) -> list[ExhibitRef]:
    filings = await find_earnings_8k_filings(client, company_name=company_name, cik=cik)
    exhibits: list[ExhibitRef] = []
    seen_urls: set[str] = set()

    for filing in filings[:max_filings]:
        try:
            index_html, index_url = await fetch_filing_index_html(client, cik, filing)
            for ex in find_exhibits_on_index_html(index_html, index_url, filing):
                if ex.document_url not in seen_urls:
                    seen_urls.add(ex.document_url)
                    exhibits.append(ex)
        except Exception as exc:
            logger.warning(
                "Index/exhibits failed %s %s: %s",
                ticker,
                filing.accession_number,
                exc,
            )

    return exhibits


async def scrape_exhibit(
    client: EdgarClient,
    exhibit: ExhibitRef,
    *,
    ticker: str,
    company_name: str,
) -> Optional[TranscriptData]:
    if await transcript_exists(source_url=exhibit.document_url):
        logger.info("Skipping existing transcript %s", exhibit.document_url)
        return None

    try:
        content = await client.get_text(exhibit.document_url)
        data = parse_exhibit_transcript(
            exhibit,
            ticker=ticker,
            company_name=company_name,
            raw_content=content,
        )
        if data:
            await store_transcript(data)
        return data
    except Exception as exc:
        logger.error(
            "scrape_exhibit failed %s %s: %s",
            ticker,
            exhibit.document_url,
            exc,
            exc_info=True,
        )
        return None


async def scrape_company_transcripts(
    *,
    ticker: str,
    company_name: str,
    cik: str,
    max_transcripts: int = 8,
) -> int:
    """Discover and scrape up to *max_transcripts* EDGAR exhibit transcripts."""
    stored = 0
    async with EdgarClient() as client:
        exhibits = await discover_exhibits_for_company(
            client,
            ticker=ticker,
            company_name=company_name,
            cik=cik,
        )
        for exhibit in exhibits:
            if stored >= max_transcripts:
                break
            data = await scrape_exhibit(
                client,
                exhibit,
                ticker=ticker,
                company_name=company_name,
            )
            if data and len(data.raw_text) >= MIN_TRANSCRIPT_CHARS:
                stored += 1
    return stored


async def scrape_latest_transcript(
    ticker: str,
    *,
    company_name: str,
    cik: str,
) -> Optional[TranscriptData]:
    async with EdgarClient() as client:
        exhibits = await discover_exhibits_for_company(
            client,
            ticker=ticker,
            company_name=company_name,
            cik=cik,
            max_filings=15,
        )
        if not exhibits:
            logger.warning("No EDGAR transcript exhibits for %s", ticker)
            return None
        return await scrape_exhibit(
            client,
            exhibits[0],
            ticker=ticker,
            company_name=company_name,
        )


async def scrape_historical_transcripts(
    tickers: list[str],
    *,
    company_by_ticker: dict[str, tuple[str, str]],
    max_transcripts_per_ticker: int = 8,
) -> dict[str, int]:
    stats: dict[str, int] = {}
    for ticker in tickers:
        ticker_u = ticker.upper()
        meta = company_by_ticker.get(ticker_u)
        if not meta:
            stats[ticker_u] = 0
            continue
        company_name, cik = meta
        if not cik:
            stats[ticker_u] = 0
            continue
        try:
            count = await scrape_company_transcripts(
                ticker=ticker_u,
                company_name=company_name,
                cik=cik,
                max_transcripts=max_transcripts_per_ticker,
            )
            stats[ticker_u] = count
        except Exception as exc:
            logger.error("Transcript seed failed for %s: %s", ticker_u, exc, exc_info=True)
            stats[ticker_u] = 0
    return stats


# Backward-compatible aliases (no Motley Fool pacing)
REQUEST_DELAY_SEC = EDGAR_SLEEP_SEC


def scrape_transcript(url: str, ticker: str, html: Optional[str] = None) -> Optional[TranscriptData]:
    """Parse a single exhibit URL (sync helper for tests)."""
    exhibit = ExhibitRef(
        accession_number="",
        accession_dashed="",
        filed_at=None,
        exhibit_label="",
        document_url=url,
        filename=url.split("/")[-1],
    )
    content = html
    if content is None:
        with httpx.Client(
            headers={"User-Agent": SEC_USER_AGENT},
            timeout=120.0,
            follow_redirects=True,
        ) as client:
            content = client.get(url).text
    return parse_exhibit_transcript(
        exhibit,
        ticker=ticker,
        company_name=ticker,
        raw_content=content,
    )


async def get_transcript_urls_async(ticker: str) -> list[str]:
    """Return exhibit document URLs for a ticker (discovery only)."""
    async with AsyncSessionLocal() as session:
        from backend.app.models import Company

        company = await session.scalar(
            select(Company).where(Company.ticker == ticker.upper())
        )
    if not company or not company.cik_number:
        return []

    async with EdgarClient() as client:
        exhibits = await discover_exhibits_for_company(
            client,
            ticker=ticker,
            company_name=company.company_name or ticker,
            cik=company.cik_number,
        )
    return [e.document_url for e in exhibits]


def get_transcript_urls(ticker: str, html_pages: Optional[list[str]] = None) -> list[str]:
    return asyncio.run(get_transcript_urls_async(ticker))
