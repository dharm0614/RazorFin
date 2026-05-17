"""Forensic delta comparison between consecutive SEC filings."""

from __future__ import annotations

import json
import logging
import os
import re
from collections import defaultdict
from typing import Any, Final, Optional
from uuid import UUID

import anthropic
from sqlalchemy import select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Chunk, Filing

logger = logging.getLogger(__name__)

ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
MAX_SECTION_CHARS: Final[int] = 14_000

DELTA_SYSTEM_PROMPT = """You are a forensic financial analyst comparing two consecutive SEC filings from the same company.
Identify only changes that would be material to a retail investor who owns this stock.
Ignore minor wording updates, routine legal boilerplate changes, and formatting differences.
Focus on substantive changes to risk factors, financial condition disclosures, accounting policies, legal proceedings, management outlook language, going concern language, executive changes, and any new disclosures that did not exist in the previous filing.
Return your response as valid JSON only with no additional text.
The JSON should be an array of change objects each with section_name, change_type, old_text, new_text, and explanation fields.
change_type must be one of: added, removed, modified."""

_COMPARISON_USER_TEMPLATE = """Compare the OLD and NEW versions of section "{section_name}" from two consecutive SEC filings.

Return a JSON array of material changes for this section only. If there are no material changes return an empty array [].

OLD VERSION:
{old_text}

NEW VERSION:
{new_text}"""


async def _fetch_section_texts(filing_id: UUID) -> dict[str, str]:
    """Concatenate chunk text per section_name for a filing."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Chunk)
            .where(Chunk.filing_id == filing_id)
            .order_by(Chunk.chunk_index)
        )
        chunks = list(result.scalars().all())

    by_section: dict[str, list[str]] = defaultdict(list)
    for chunk in chunks:
        section = chunk.section_name or "General"
        if chunk.raw_text:
            by_section[section].append(chunk.raw_text)

    return {
        section: "\n\n".join(parts)
        for section, parts in by_section.items()
        if parts
    }


def _truncate(text: str, limit: int = MAX_SECTION_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n[... section truncated for comparison ...]"


def _parse_changes_json(raw: str) -> list[dict[str, Any]]:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\[[\s\S]*\]", raw)
        if not match:
            logger.warning("Could not parse Claude delta JSON: %s", raw[:200])
            return []
        data = json.loads(match.group())

    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]


async def _compare_section(
    client: anthropic.AsyncAnthropic,
    section_name: str,
    old_text: str,
    new_text: str,
) -> list[dict[str, Any]]:
    user_message = _COMPARISON_USER_TEMPLATE.format(
        section_name=section_name,
        old_text=_truncate(old_text),
        new_text=_truncate(new_text),
    )
    response = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=2000,
        system=DELTA_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    text_parts: list[str] = []
    for block in response.content:
        if block.type == "text":
            text_parts.append(block.text)
    changes = _parse_changes_json("".join(text_parts))
    for change in changes:
        change.setdefault("section_name", section_name)
        change.setdefault("change_type", "modified")
        change.setdefault("old_text", "")
        change.setdefault("new_text", "")
        change.setdefault("explanation", "")
    return changes


def _section_only_change(
    section_name: str,
    change_type: str,
    text: str,
    explanation: str,
) -> dict[str, Any]:
    return {
        "section_name": section_name,
        "change_type": change_type,
        "old_text": text if change_type != "added" else "",
        "new_text": text if change_type != "removed" else "",
        "explanation": explanation,
    }


async def compare_filings(
    new_filing_id: UUID,
    previous_filing_id: UUID,
    ticker: str,
) -> list[dict[str, Any]]:
    """
    Compare two consecutive filings section-by-section and return material language changes.
    """
    _ = ticker
    async with AsyncSessionLocal() as session:
        new_filing = await session.get(Filing, new_filing_id)
        prev_filing = await session.get(Filing, previous_filing_id)
    if new_filing is None or prev_filing is None:
        raise ValueError("Both filing IDs must exist in PostgreSQL")

    new_sections = await _fetch_section_texts(new_filing_id)
    prev_sections = await _fetch_section_texts(previous_filing_id)

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    all_changes: list[dict[str, Any]] = []

    common = set(new_sections) & set(prev_sections)
    only_new = set(new_sections) - set(prev_sections)
    only_old = set(prev_sections) - set(new_sections)

    for section_name in sorted(common):
        if old_text := prev_sections[section_name]:
            new_text = new_sections[section_name]
            if old_text.strip() == new_text.strip():
                continue
            try:
                section_changes = await _compare_section(
                    client, section_name, old_text, new_text
                )
                all_changes.extend(section_changes)
            except Exception as exc:
                logger.error("Delta compare failed for section %s: %s", section_name, exc)

    for section_name in sorted(only_new):
        text = new_sections[section_name]
        all_changes.append(
            _section_only_change(
                section_name,
                "added",
                text[:2000],
                f"New section '{section_name}' appears in the current filing and was not present in the prior filing.",
            )
        )

    for section_name in sorted(only_old):
        text = prev_sections[section_name]
        all_changes.append(
            _section_only_change(
                section_name,
                "removed",
                text[:2000],
                f"Section '{section_name}' was present in the prior filing but is missing from the current filing.",
            )
        )

    logger.info(
        "Delta comparison %s vs %s — %s changes identified",
        new_filing_id,
        previous_filing_id,
        len(all_changes),
    )
    return all_changes
