"""EDGAR document download helpers shared by historical seed scripts."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable, Awaitable, Optional
from urllib.parse import urljoin

from backend.workers.edgar.poller import _normalize_cik

_ACCESSION_DASHED_RE = re.compile(r"(\d{10}-\d{2}-\d{6})")
_ACCESSION_NODASH_PATH_RE = re.compile(r"/data/\d+/([0-9]{18})/")


def normalize_accession(accession: str) -> str:
    return accession.replace("-", "").strip()


def accession_from_sec_url(url: str) -> Optional[str]:
    """Derive dashed accession from an SEC Archives URL when FMP omits it."""
    if not url:
        return None
    match = _ACCESSION_DASHED_RE.search(url)
    if match:
        return match.group(1)
    match = _ACCESSION_NODASH_PATH_RE.search(url)
    if match:
        raw = match.group(1)
        return f"{raw[:10]}-{raw[10:12]}-{raw[12:]}"
    return None


def parse_filed_at(filed: str) -> Optional[datetime]:
    if not filed:
        return None
    try:
        return datetime.strptime(filed[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def build_filing_index_json_url(cik: str, accession_number: str) -> str:
    cik_path = _normalize_cik(cik)
    accession_nodash = normalize_accession(accession_number)
    return (
        f"https://www.sec.gov/Archives/edgar/data/{cik_path}/"
        f"{accession_nodash}/{accession_nodash}-index.json"
    )


def _parse_index_items(index_payload: dict[str, Any]) -> list[dict[str, Any]]:
    directory = index_payload.get("directory") or {}
    items = directory.get("item")
    if items is None:
        return []
    if isinstance(items, dict):
        return [items]
    if isinstance(items, list):
        return [item for item in items if isinstance(item, dict)]
    return []


def find_primary_document_from_index(
    index_payload: dict[str, Any],
    cik: str,
    accession_number: str,
    filing_type: str,
) -> Optional[str]:
    items = _parse_index_items(index_payload)
    if not items:
        return None

    filing_type_upper = filing_type.upper()
    htm_candidates: list[tuple[int, int, str]] = []
    xml_candidates: list[tuple[int, int, str]] = []

    for idx, item in enumerate(items):
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        lower = name.lower()
        if "index" in lower or lower.endswith(".xsl"):
            continue

        size_raw = str(item.get("size") or "0")
        size_digits = "".join(ch for ch in size_raw if ch.isdigit())
        size = int(size_digits) if size_digits else 0
        bonus = 1_000_000_000 if filing_type_upper in lower else 0

        if lower.endswith((".htm", ".html")):
            if len(lower) < 8 and lower.startswith("r") and lower.endswith(".htm"):
                continue
            htm_candidates.append((bonus + size, -idx, name))
        elif lower.endswith(".xml") and "xsl" not in lower:
            xml_candidates.append((bonus + size, -idx, name))

    if filing_type_upper == "4" or filing_type_upper.startswith("4"):
        pool = xml_candidates or htm_candidates
    else:
        pool = htm_candidates or xml_candidates

    if not pool:
        return None

    _, _, filename = max(pool, key=lambda row: row[0])
    return build_document_url(cik, accession_number, filename)


def build_document_url(cik: str, accession_number: str, filename: str) -> str:
    cik_path = _normalize_cik(cik)
    accession_nodash = normalize_accession(accession_number)
    base = f"https://www.sec.gov/Archives/edgar/data/{cik_path}/{accession_nodash}/"
    return urljoin(base, filename)


def document_url_from_hit_id(
    cik: str,
    accession_number: str,
    hit_id: str,
) -> Optional[str]:
    """Build EDGAR Archives URL from EFTS hit _id (accession:filename)."""
    if ":" not in hit_id:
        return None
    filename = hit_id.split(":", 1)[1].strip()
    if not filename:
        return None
    return build_document_url(cik, accession_number, filename)


async def download_primary_document(
    get_text: Callable[[str], Awaitable[str]],
    get_json: Callable[[str], Awaitable[dict[str, Any]]],
    cik: str,
    accession_number: str,
    filing_type: str,
    *,
    hit_id: Optional[str] = None,
) -> Optional[str]:
    if hit_id:
        direct_url = document_url_from_hit_id(cik, accession_number, hit_id)
        if direct_url:
            try:
                content = await get_text(direct_url)
                if content and len(content.strip()) >= 50:
                    return content
            except Exception:
                pass

    index_url = build_filing_index_json_url(cik, accession_number)
    try:
        index_payload = await get_json(index_url)
    except Exception:
        index_payload = None

    if index_payload:
        doc_url = find_primary_document_from_index(
            index_payload, cik, accession_number, filing_type
        )
        if doc_url:
            try:
                return await get_text(doc_url)
            except Exception:
                pass

    return None
