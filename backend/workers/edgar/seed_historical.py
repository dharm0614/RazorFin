"""
Historical SEC filing seed: 2 years of 10-K, 10-Q, and 8-K via EDGAR full-text search (EFTS).

Run:
  python -m backend.workers.edgar.seed_historical --top300
  python -m backend.workers.edgar.seed_historical --top1000
  python -m backend.workers.edgar.seed_historical --top300 --cheap-parse --fast-embed

Parallel shards (four processes on top300):
  --offset 0   --limit 75
  --offset 75  --limit 75
  --offset 150 --limit 75
  --offset 225
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import sys
import time as time_module
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, urljoin
from uuid import UUID

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal, DB_WRITE_BREATHING_SEC, engine
from backend.app.models import Company, Filing
from backend.workers.edgar.poller import (
    SEC_USER_AGENT,
    SecRateLimiter,
    _normalize_cik,
    accession_exists,
    fetch_with_retry,
)
from backend.workers.edgar.seed_historical_docs import (
    download_primary_document,
    normalize_accession,
    parse_filed_at,
)
from backend.workers.edgar.top_companies import RUSSELL_1000_TICKERS, TOP_300_TICKERS
from backend.workers.processing.filing_processor import (
    FilingStepTimings,
    process_filing_record,
)

PARSE_METHOD_LLAMAPARSE = "LlamaParse"
PARSE_METHOD_CHEAP = "Cheap parse"
BROWSE_EDGAR_BASE = "https://www.sec.gov/cgi-bin/browse-edgar"

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_LOG = Path("/home/ubuntu/edgar.log")
LOG_PATH = Path(os.getenv("SEED_EDGAR_LOG", _DEFAULT_LOG))


def _resolve_log_path() -> Path:
    if LOG_PATH.parent.exists() or LOG_PATH.parent == Path("/home/ubuntu"):
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            return LOG_PATH
        except OSError:
            pass
    fallback = PROJECT_ROOT / "logs" / "edgar.log"
    fallback.parent.mkdir(parents=True, exist_ok=True)
    return fallback
EFTS_BASE = "https://efts.sec.gov/LATEST/search-index"
SEED_FORMS = "10-K,10-Q,8-K"
SEED_FILING_TYPES = frozenset({"10-K", "10-Q", "8-K"})
EDGAR_SLEEP_SEC = 1.0
LLAMAPARSE_SLEEP_SEC = 2.0
PROGRESS_EVERY_N_FILINGS = 10
EFTS_PAGE_SIZE = 100
YEARS_LOOKBACK = 2
BACKOFF_INITIAL_SEC = 10.0
BACKOFF_MAX_SEC = 120.0
MAX_EFTS_RETRIES = 8
FAST_EMBED_BATCH_SIZE = 32
FAST_EMBED_BATCH_DELAY_SEC = 0.5


@dataclass(frozen=True, slots=True)
class EftsFiling:
    accession_number: str
    accession_dashed: str
    filing_type: str
    filed_at: Optional[datetime]
    cik: str
    hit_id: str = ""


@dataclass
class RunStats:
    filings_processed: int = 0
    filings_skipped: int = 0
    filings_failed: int = 0


async def _inc_stat(
    stats: RunStats,
    field: str,
    lock: Optional[asyncio.Lock] = None,
    amount: int = 1,
) -> None:
    if lock:
        async with lock:
            setattr(stats, field, getattr(stats, field) + amount)
    else:
        setattr(stats, field, getattr(stats, field) + amount)


def setup_logging() -> None:
    log_file = _resolve_log_path()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    for handler in (
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ):
        handler.setFormatter(fmt)
        root.addHandler(handler)


def _normalize_form(form: str) -> str:
    base = (form or "").split("/")[0].upper().strip()
    return base


def _is_primary_filing_hit(source: dict[str, Any], form: str) -> bool:
    """Prefer main filing document over exhibits."""
    file_type = str(source.get("file_type") or "").upper()
    form_upper = form.upper()
    if file_type in (form_upper, f"{form_upper}/A"):
        return True
    try:
        seq = int(source.get("sequence") or 99)
    except (TypeError, ValueError):
        seq = 99
    return seq == 1 and file_type.startswith(form_upper.split("-")[0])


def dedupe_efts_hits(hits: list[dict[str, Any]], company_cik: str) -> list[EftsFiling]:
    """Collapse EFTS hits to one primary row per accession + form."""
    cik_digits = "".join(ch for ch in company_cik if ch.isdigit()).lstrip("0") or "0"
    best: dict[tuple[str, str], tuple[int, EftsFiling]] = {}

    for hit in hits:
        source = hit.get("_source") or {}
        ciks = source.get("ciks") or []
        if ciks and cik_digits not in {
            "".join(ch for ch in str(c) if ch.isdigit()).lstrip("0") or "0" for c in ciks
        }:
            continue

        form = _normalize_form(str(source.get("form") or ""))
        if form not in SEED_FILING_TYPES:
            continue
        if not _is_primary_filing_hit(source, form):
            continue

        adsh = str(source.get("adsh") or "").strip()
        if not adsh:
            continue

        accession_nodash = normalize_accession(adsh)
        filed_at = parse_filed_at(str(source.get("file_date") or ""))
        try:
            seq = int(source.get("sequence") or 99)
        except (TypeError, ValueError):
            seq = 99

        hit_id = str(hit.get("_id") or "")
        key = (accession_nodash, form)
        candidate = EftsFiling(
            accession_number=accession_nodash,
            accession_dashed=adsh if "-" in adsh else accession_nodash,
            filing_type=form,
            filed_at=filed_at,
            cik=company_cik,
            hit_id=hit_id,
        )
        prev = best.get(key)
        if prev is None or seq < prev[0]:
            best[key] = (seq, candidate)

    return [row[1] for row in best.values()]


def build_browse_edgar_url(cik: str, filing_type: str) -> str:
    cik_param = _normalize_cik(cik).lstrip("0") or "0"
    return (
        f"{BROWSE_EDGAR_BASE}?action=getcompany"
        f"&CIK={quote(cik_param)}"
        f"&type={quote(filing_type)}"
        f"&dateb=&owner=include&count=40"
    )


def _looks_like_html(content: str) -> bool:
    sample = content.lstrip()[:2000].lower()
    return "<html" in sample or "<body" in sample or "<table" in sample


def extract_text_from_document(content: str) -> str:
    """Extract plain text from HTML or return plain text as-is."""
    if _looks_like_html(content):
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return soup.get_text(separator="\n", strip=True)
    return content


def clean_cheap_parse_text(text: str) -> str:
    """Normalize whitespace and drop header/page-noise lines."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        if len(stripped) < 20:
            continue
        if re.fullmatch(r"[\d\-\.\s]+", stripped):
            continue
        cleaned_lines.append(stripped)
    return "\n".join(cleaned_lines).strip()


def _parse_size_cell(text: str) -> int:
    digits = "".join(ch for ch in text if ch.isdigit())
    return int(digits) if digits else 0


def find_primary_document_url_from_html_index(
    index_html: str,
    page_url: str,
) -> Optional[str]:
    """Pick the largest .htm / .html / .txt link on a filing index page."""
    soup = BeautifulSoup(index_html, "html.parser")
    candidates: list[tuple[int, str]] = []

    for tr in soup.find_all("tr"):
        cells = tr.find_all("td")
        if not cells:
            continue
        size = 0
        for cell in cells:
            cell_text = cell.get_text(strip=True)
            if re.fullmatch(r"[\d,]+", cell_text.replace(",", "")):
                size = max(size, _parse_size_cell(cell_text))
        for link in tr.find_all("a", href=True):
            href = str(link["href"]).strip()
            lower = href.lower()
            if not lower.endswith((".htm", ".html", ".txt")):
                continue
            if lower.endswith("-index.htm") or lower.endswith("-index.html"):
                continue
            if "index" in lower.split("/")[-1] and lower.endswith(".htm"):
                continue
            full_url = urljoin(page_url, href)
            candidates.append((size, full_url))

    if not candidates:
        for link in soup.find_all("a", href=True):
            href = str(link["href"]).strip()
            lower = href.lower()
            if not lower.endswith((".htm", ".html", ".txt")):
                continue
            if "-index." in lower:
                continue
            candidates.append((0, urljoin(page_url, href)))

    if not candidates:
        return None
    return max(candidates, key=lambda row: row[0])[1]


def find_filing_index_url_on_browse_edgar(
    browse_html: str,
    accession_number: str,
    *,
    accession_dashed: str = "",
) -> Optional[str]:
    """Locate the filing documents/index link for an accession on browse-edgar."""
    acc_nodash = normalize_accession(accession_number)
    acc_variants = {acc_nodash, accession_dashed.replace("-", "") if accession_dashed else ""}
    if accession_dashed:
        acc_variants.add(accession_dashed)
    soup = BeautifulSoup(browse_html, "html.parser")

    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        href_nodash = href.replace("-", "")
        if not any(variant and variant in href_nodash for variant in acc_variants if variant):
            continue
        lower = href.lower()
        if "index" in lower or "/archives/edgar/data/" in lower:
            if href.startswith("http"):
                return href
            return urljoin("https://www.sec.gov", href)
    return None


def log_step_timing(
    step: int,
    label: str,
    elapsed_sec: float,
    ticker: str,
    accession: str,
) -> None:
    line = (
        f"[timing] Step {step} — {label}: {elapsed_sec:.2f}s "
        f"({ticker} {accession})"
    )
    logger.info(line)
    print(line, flush=True)


def log_timing_summary(
    timings: FilingStepTimings,
    ticker: str,
    accession: str,
) -> None:
    rows = [
        (1, "EDGAR EFTS search", timings.efts_sec),
        (2, "browse-edgar index fetch", timings.browse_edgar_sec),
        (3, "Primary document fetch", timings.primary_doc_sec),
        (4, "BeautifulSoup parse + text cleaning", timings.parse_clean_sec),
        (5, "build_chunks", timings.build_chunks_sec),
        (6, "Voyage AI embedding generation", timings.voyage_embed_sec),
        (7, "Pinecone upsert", timings.pinecone_upsert_sec),
        (8, "PostgreSQL insert (filing + chunks)", timings.postgres_filing_sec + timings.postgres_chunks_sec),
    ]
    print(f"\n[timing] Summary for {ticker} {accession}:", flush=True)
    logger.info("Timing summary for %s %s", ticker, accession)
    accounted = 0.0
    for step, label, sec in rows:
        if sec > 0:
            log_step_timing(step, label, sec, ticker, accession)
            accounted += sec
    if timings.voyage_rate_limit_sleep_sec > 0:
        extra = (
            f"[timing] Voyage rate-limit sleep (between batches): "
            f"{timings.voyage_rate_limit_sleep_sec:.2f}s ({ticker} {accession})"
        )
        logger.info(extra)
        print(extra, flush=True)
        accounted += timings.voyage_rate_limit_sleep_sec
    total = timings.total_sec()
    summary = (
        f"[timing] Total (accounted): {accounted:.2f}s | "
        f"wall-clock total: {total:.2f}s ({ticker} {accession})"
    )
    logger.info(summary)
    print(summary + "\n", flush=True)


async def cheap_parse_filing_text(
    sec: SecClient,
    *,
    cik: str,
    filing: EftsFiling,
    timings: FilingStepTimings,
    ticker: str,
) -> Optional[str]:
    """
    Fetch primary document via browse-edgar + index page, extract and clean text.
    Falls back to EFTS/index.json download when browse-edgar does not list the filing.
    """
    accession = filing.accession_number
    browse_url = build_browse_edgar_url(cik, filing.filing_type)
    index_url: Optional[str] = None
    doc_url: Optional[str] = None
    index_html: Optional[str] = None
    raw_content: Optional[str] = None

    t0 = time_module.perf_counter()
    try:
        browse_html = await sec.get_text(browse_url)
        index_url = find_filing_index_url_on_browse_edgar(
            browse_html,
            filing.accession_number,
            accession_dashed=filing.accession_dashed,
        )
        if index_url:
            index_html = await sec.get_text(index_url)
            doc_url = find_primary_document_url_from_html_index(index_html, index_url)
    except Exception as exc:
        logger.warning("browse-edgar fetch failed for %s: %s", accession, exc)
    timings.browse_edgar_sec = time_module.perf_counter() - t0
    log_step_timing(2, "browse-edgar index fetch", timings.browse_edgar_sec, ticker, accession)

    t0 = time_module.perf_counter()
    try:
        if doc_url:
            raw_content = await sec.get_text(doc_url)
        else:
            raw_content = await download_primary_document(
                sec.get_text,
                sec.get_json,
                cik,
                filing.accession_number,
                filing.filing_type,
                hit_id=filing.hit_id or None,
            )
    except Exception as exc:
        logger.warning("Primary document fetch failed for %s: %s", accession, exc)
        raw_content = None
    timings.primary_doc_sec = time_module.perf_counter() - t0
    log_step_timing(3, "Primary document fetch", timings.primary_doc_sec, ticker, accession)

    if not raw_content:
        return None

    t0 = time_module.perf_counter()
    extracted = extract_text_from_document(raw_content)
    cleaned = clean_cheap_parse_text(extracted)
    timings.parse_clean_sec = time_module.perf_counter() - t0
    log_step_timing(
        4,
        "BeautifulSoup parse + text cleaning",
        timings.parse_clean_sec,
        ticker,
        accession,
    )
    return cleaned


def build_efts_url(
    ticker: str,
    *,
    start_dt: str,
    end_dt: str,
    from_offset: int,
    size: int,
) -> str:
    return (
        f"{EFTS_BASE}?q={quote(ticker)}"
        f"&dateRange=custom"
        f"&startdt={start_dt}"
        f"&enddt={end_dt}"
        f"&forms={SEED_FORMS}"
        f"&from={from_offset}"
        f"&size={size}"
    )


class SecClient:
    def __init__(self, edgar_delay: float = EDGAR_SLEEP_SEC) -> None:
        self._limiter = SecRateLimiter(max_per_second=1.0)
        self._edgar_delay = edgar_delay
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> SecClient:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": SEC_USER_AGENT},
            timeout=120.0,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._client:
            await self._client.aclose()

    async def get_json(self, url: str) -> dict[str, Any]:
        assert self._client is not None
        await self._limiter.acquire()
        response = await self._client.get(url, follow_redirects=True)
        await asyncio.sleep(self._edgar_delay)
        response.raise_for_status()
        return response.json()

    async def get_text(self, url: str) -> str:
        assert self._client is not None
        text = await fetch_with_retry(self._client, self._limiter, url)
        await asyncio.sleep(self._edgar_delay)
        return text


async def fetch_efts_filings(sec: SecClient, ticker: str, cik: str) -> list[EftsFiling]:
    end_dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    start_dt = (
        datetime.now(timezone.utc) - timedelta(days=365 * YEARS_LOOKBACK)
    ).strftime("%Y-%m-%d")

    all_hits: list[dict[str, Any]] = []
    offset = 0
    total = None

    while True:
        url = build_efts_url(
            ticker,
            start_dt=start_dt,
            end_dt=end_dt,
            from_offset=offset,
            size=EFTS_PAGE_SIZE,
        )
        payload: dict[str, Any] | None = None
        backoff = BACKOFF_INITIAL_SEC
        for attempt in range(MAX_EFTS_RETRIES):
            try:
                payload = await sec.get_json(url)
                break
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (429, 500, 502, 503) and attempt < MAX_EFTS_RETRIES - 1:
                    logger.warning(
                        "EFTS %s for %s, retry in %.0fs",
                        exc.response.status_code,
                        ticker,
                        backoff,
                    )
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, BACKOFF_MAX_SEC)
                    continue
                logger.error("EFTS search failed for %s: %s", ticker, exc)
                break
            except Exception as exc:
                logger.error("EFTS search failed for %s: %s", ticker, exc)
                break
        if payload is None:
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

    return dedupe_efts_hits(all_hits, cik)


async def load_companies_ordered(universe: list[str]) -> list[Company]:
    """Companies in *universe* order (Russell list ≈ market-cap rank)."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company).where(
                Company.ticker.in_([t.upper() for t in universe]),
                Company.cik_number.isnot(None),
            )
        )
        by_ticker = {c.ticker.upper(): c for c in result.scalars().all()}

    ordered: list[Company] = []
    for symbol in universe:
        company = by_ticker.get(symbol.upper())
        if company:
            ordered.append(company)
    return ordered


def slice_companies_window(
    companies: list[Company],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
) -> list[Company]:
    """Return companies[offset : offset+limit] for parallel seed shards."""
    if offset < 0:
        raise ValueError("offset must be >= 0")
    if offset >= len(companies):
        return []
    end = offset + limit if limit is not None else None
    return companies[offset:end]


async def store_pending_filing(
    ticker: str,
    filing: EftsFiling,
    raw_text: str,
) -> Optional[UUID]:
    async with AsyncSessionLocal() as session:
        record = Filing(
            ticker=ticker.upper(),
            filing_type=filing.filing_type,
            filed_at=filing.filed_at,
            accession_number=filing.accession_number,
            raw_text=raw_text,
            processing_status="pending",
        )
        session.add(record)
        await session.commit()
        await asyncio.sleep(DB_WRITE_BREATHING_SEC)
        await session.refresh(record)
        return record.id


def log_progress(
    ticker: str,
    filing: EftsFiling,
    stats: RunStats,
) -> None:
    filed = (
        filing.filed_at.strftime("%Y-%m-%d")
        if filing.filed_at
        else "unknown-date"
    )
    msg = (
        f"[progress] cumulative={stats.filings_processed} "
        f"ticker={ticker} form={filing.filing_type} filed={filed} "
        f"accession={filing.accession_number}"
    )
    logger.info(msg)
    print(msg, flush=True)


async def process_one_filing(
    sec: SecClient,
    company: Company,
    filing: EftsFiling,
    stats: RunStats,
    *,
    cheap_parse: bool = False,
    fast_embed: bool = False,
    efts_sec: float = 0.0,
    stats_lock: Optional[asyncio.Lock] = None,
) -> None:
    ticker = company.ticker.upper()
    cik = company.cik_number or filing.cik
    accession = filing.accession_number
    parse_method = PARSE_METHOD_CHEAP if cheap_parse else PARSE_METHOD_LLAMAPARSE
    step_timings = FilingStepTimings(efts_sec=efts_sec) if cheap_parse else None

    if cheap_parse and efts_sec > 0:
        log_step_timing(1, "EDGAR EFTS search", efts_sec, ticker, accession)

    async with AsyncSessionLocal() as session:
        if await accession_exists(session, filing.accession_number):
            await _inc_stat(stats, "filings_skipped", stats_lock)
            return

    pipeline_cleaned: Optional[str] = None
    store_text: str = ""

    try:
        if cheap_parse:
            assert step_timings is not None
            pipeline_cleaned = await cheap_parse_filing_text(
                sec,
                cik=cik,
                filing=filing,
                timings=step_timings,
                ticker=ticker,
            )
            store_text = pipeline_cleaned or ""
        else:
            store_text = (
                await download_primary_document(
                    sec.get_text,
                    sec.get_json,
                    cik,
                    filing.accession_number,
                    filing.filing_type,
                    hit_id=filing.hit_id or None,
                )
                or ""
            )
    except Exception as exc:
        logger.error(
            "Download failed %s %s: %s",
            ticker,
            filing.accession_number,
            exc,
            exc_info=True,
        )
        await _inc_stat(stats, "filings_failed", stats_lock)
        return

    if not store_text or len(store_text.strip()) < 200:
        logger.warning("Empty document %s %s", ticker, filing.accession_number)
        await _inc_stat(stats, "filings_failed", stats_lock)
        return

    logger.info(
        "Parse method: %s — %s %s (%s)",
        parse_method,
        ticker,
        filing.filing_type,
        filing.accession_number,
    )

    try:
        t_pg = time_module.perf_counter()
        filing_id = await store_pending_filing(ticker, filing, store_text)
        if step_timings is not None:
            step_timings.postgres_filing_sec = time_module.perf_counter() - t_pg
    except Exception as exc:
        logger.error(
            "DB insert failed %s %s: %s",
            ticker,
            filing.accession_number,
            exc,
            exc_info=True,
        )
        await _inc_stat(stats, "filings_failed", stats_lock)
        return

    if filing_id is None:
        await _inc_stat(stats, "filings_failed", stats_lock)
        return

    voyage_batch_size: Optional[int] = None
    voyage_batch_delay_sec: Optional[float] = None
    if fast_embed:
        voyage_batch_size = FAST_EMBED_BATCH_SIZE
        voyage_batch_delay_sec = FAST_EMBED_BATCH_DELAY_SEC

    try:
        result = await process_filing_record(
            filing_id,
            ticker,
            cleaned_text=pipeline_cleaned if cheap_parse else None,
            parse_method=parse_method,
            step_timings=step_timings,
            voyage_batch_size=voyage_batch_size,
            voyage_batch_delay_sec=voyage_batch_delay_sec,
        )
        if not cheap_parse:
            await asyncio.sleep(LLAMAPARSE_SLEEP_SEC)
        if cheap_parse and step_timings is not None:
            if result.step_timings:
                step_timings.build_chunks_sec = result.step_timings.build_chunks_sec
                step_timings.voyage_embed_sec = result.step_timings.voyage_embed_sec
                step_timings.pinecone_upsert_sec = result.step_timings.pinecone_upsert_sec
                step_timings.postgres_chunks_sec = result.step_timings.postgres_chunks_sec
                step_timings.voyage_rate_limit_sleep_sec = (
                    result.step_timings.voyage_rate_limit_sleep_sec
                )
            log_step_timing(
                5,
                "build_chunks",
                step_timings.build_chunks_sec,
                ticker,
                accession,
            )
            log_step_timing(
                6,
                "Voyage AI embedding generation",
                step_timings.voyage_embed_sec,
                ticker,
                accession,
            )
            log_step_timing(
                7,
                "Pinecone upsert",
                step_timings.pinecone_upsert_sec,
                ticker,
                accession,
            )
            log_step_timing(
                8,
                "PostgreSQL insert (filing + chunks)",
                step_timings.postgres_filing_sec + step_timings.postgres_chunks_sec,
                ticker,
                accession,
            )
            log_timing_summary(step_timings, ticker, accession)
        if result.success:
            await _inc_stat(stats, "filings_processed", stats_lock)
            if stats_lock:
                async with stats_lock:
                    show_progress = stats.filings_processed % PROGRESS_EVERY_N_FILINGS == 0
            else:
                show_progress = stats.filings_processed % PROGRESS_EVERY_N_FILINGS == 0
            if show_progress:
                log_progress(ticker, filing, stats)
        else:
            logger.error(
                "Pipeline failed %s %s: %s",
                ticker,
                filing.accession_number,
                result.error,
            )
            await _inc_stat(stats, "filings_failed", stats_lock)
    except Exception as exc:
        logger.error(
            "Pipeline exception %s %s: %s",
            ticker,
            filing.accession_number,
            exc,
            exc_info=True,
        )
        await _inc_stat(stats, "filings_failed", stats_lock)


async def _process_filings_for_company(
    sec: SecClient,
    company: Company,
    filings: list[EftsFiling],
    stats: RunStats,
    *,
    cheap_parse: bool,
    fast_embed: bool,
    efts_sec: float,
    max_workers: int,
    stats_lock: asyncio.Lock,
) -> None:
    ticker = company.ticker.upper()

    async def _run_one(filing: EftsFiling, *, efts_timing: float) -> None:
        try:
            await process_one_filing(
                sec,
                company,
                filing,
                stats,
                cheap_parse=cheap_parse,
                fast_embed=fast_embed,
                efts_sec=efts_timing,
                stats_lock=stats_lock,
            )
        except Exception as exc:
            async with stats_lock:
                logger.error(
                    "Unhandled filing error %s %s: %s",
                    ticker,
                    filing.accession_number,
                    exc,
                    exc_info=True,
                )
                stats.filings_failed += 1

    if max_workers <= 1:
        for filing in filings:
            await _run_one(filing, efts_timing=efts_sec if cheap_parse else 0.0)
        return

    sem = asyncio.Semaphore(max_workers)

    async def _bounded(filing: EftsFiling) -> None:
        async with sem:
            await _run_one(filing, efts_timing=0.0)

    await asyncio.gather(*[_bounded(f) for f in filings])


async def run_seed(
    universe: list[str],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
    max_filings: Optional[int] = None,
    max_workers: int = 1,
    cheap_parse: bool = False,
    fast_embed: bool = False,
) -> int:
    all_companies = await load_companies_ordered(universe)
    companies = slice_companies_window(all_companies, offset=offset, limit=limit)
    shard_end = offset + len(companies) - 1 if companies else offset
    parse_mode = PARSE_METHOD_CHEAP if cheap_parse else PARSE_METHOD_LLAMAPARSE
    embed_mode = (
        f"fast-embed (batch={FAST_EMBED_BATCH_SIZE}, delay={FAST_EMBED_BATCH_DELAY_SEC}s)"
        if fast_embed
        else "default-embed"
    )
    range_desc = (
        f"universe rank {offset + 1}–{shard_end + 1} of {len(all_companies)}"
        if companies
        else f"empty shard at offset {offset}"
    )
    logger.info(
        "Seeding %s companies (%s, offset=%s limit=%s, max_workers=%s, parse=%s, embed=%s)",
        len(companies),
        range_desc,
        offset,
        limit if limit is not None else "none",
        max_workers,
        parse_mode,
        embed_mode,
    )
    print(
        f"Seeding {len(companies)} companies — {range_desc} "
        f"(offset={offset}, limit={limit if limit is not None else 'none'}, "
        f"max_workers={max_workers}, {parse_mode}, {embed_mode})\n"
    )
    if not companies:
        logger.warning("No companies in shard (offset=%s limit=%s)", offset, limit)
        print("No companies to process in this shard.\n")
        return 0

    stats = RunStats()
    stats_lock = asyncio.Lock()
    started = time_module.monotonic()

    async with SecClient() as sec:
        for idx, company in enumerate(companies, start=1):
            ticker = company.ticker.upper()
            cik = company.cik_number or ""
            universe_rank = offset + idx
            logger.info(
                "Company %s/%s (universe #%s): %s (CIK %s)",
                idx,
                len(companies),
                universe_rank,
                ticker,
                cik,
            )

            efts_sec = 0.0
            try:
                t_efts = time_module.perf_counter()
                filings = await fetch_efts_filings(sec, ticker, cik)
                efts_sec = time_module.perf_counter() - t_efts
            except Exception as exc:
                logger.error("EFTS listing failed for %s: %s", ticker, exc, exc_info=True)
                continue

            if max_filings is not None and max_filings > 0:
                filings = filings[:max_filings]
            logger.info("Found %s filings for %s", len(filings), ticker)
            await _process_filings_for_company(
                sec,
                company,
                filings,
                stats,
                cheap_parse=cheap_parse,
                fast_embed=fast_embed,
                efts_sec=efts_sec if cheap_parse else 0.0,
                max_workers=max_workers,
                stats_lock=stats_lock,
            )

    elapsed_h = (time_module.monotonic() - started) / 3600.0
    summary = (
        f"Done in {elapsed_h:.2f}h — processed={stats.filings_processed} "
        f"skipped={stats.filings_skipped} failed={stats.filings_failed}"
    )
    logger.info(summary)
    print(summary)
    return 0 if stats.filings_failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Seed 2 years of 10-K/10-Q/8-K filings via SEC EFTS + full pipeline."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--top300", action="store_true", help="Top ~300 companies by universe rank")
    group.add_argument(
        "--top1000",
        action="store_true",
        help="Russell 1000 universe (companies present in DB)",
    )
    parser.add_argument(
        "--offset",
        type=int,
        default=0,
        metavar="N",
        help="Skip the first N companies in the universe (for parallel seed shards)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        metavar="N",
        help=(
            "Process at most N companies after --offset "
            "(e.g. --offset 75 --limit 75 → ranks 76–150)"
        ),
    )
    parser.add_argument(
        "--max-filings",
        type=int,
        metavar="N",
        help="Process at most N filings per company (for testing; default: all)",
    )
    parser.add_argument(
        "--cheap-parse",
        action="store_true",
        help=(
            "Skip LlamaParse; extract text from EDGAR HTML/txt via BeautifulSoup "
            "(approximate char offsets; for historical RAG only)"
        ),
    )
    parser.add_argument(
        "--fast-embed",
        action="store_true",
        help=(
            "Seed-only: Voyage batch size 32 and 0.5s delay between batches "
            "(live poller keeps default 3 / 21s)"
        ),
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=1,
        metavar="N",
        help=(
            "Max concurrent filings per company within this process (default: 1). "
            "Use 1 for seed runs to limit DB pool usage."
        ),
    )
    return parser


async def main_async() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    setup_logging()

    args = build_parser().parse_args()

    if not os.getenv("VOYAGE_API_KEY"):
        logger.error("VOYAGE_API_KEY must be set")
        return 1
    if not args.cheap_parse and not os.getenv("LLAMAPARSE_API_KEY"):
        logger.error("LLAMAPARSE_API_KEY must be set (omit --cheap-parse to skip)")
        return 1
    universe = TOP_300_TICKERS if args.top300 else RUSSELL_1000_TICKERS[:1000]
    if args.offset < 0:
        logger.error("--offset must be >= 0")
        return 1
    if args.limit is not None and args.limit < 1:
        logger.error("--limit must be a positive integer")
        return 1
    if args.max_filings is not None and args.max_filings < 1:
        logger.error("--max-filings must be a positive integer")
        return 1
    if args.max_workers < 1:
        logger.error("--max-workers must be at least 1")
        return 1

    try:
        return await run_seed(
            universe,
            offset=args.offset,
            limit=args.limit,
            max_filings=args.max_filings,
            max_workers=args.max_workers,
            cheap_parse=args.cheap_parse,
            fast_embed=args.fast_embed,
        )
    finally:
        await engine.dispose()


def main() -> None:
    try:
        sys.exit(asyncio.run(main_async()))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(130)


if __name__ == "__main__":
    main()
