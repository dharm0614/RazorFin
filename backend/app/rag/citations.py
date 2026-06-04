"""Shared citation parsing for RazorFin receipts."""

from __future__ import annotations

import re
from uuid import UUID

CITE_INLINE_PATTERN = re.compile(
    r"\[\[CITE:([0-9a-fA-F\-]{36}):([^\]]+)\]\]"
    r"|\[CITE:([0-9a-fA-F\-]{36})\]"
    r"|CITE:([0-9a-fA-F\-]{36})",
)


def parse_cited_ids_from_answer(answer: str) -> list[UUID]:
    """Extract chunk, filing, or transcript UUIDs cited in an answer."""
    seen: set[str] = set()
    ids: list[UUID] = []
    for match in CITE_INLINE_PATTERN.finditer(answer):
        for raw in (match.group(1), match.group(3), match.group(4)):
            if not raw or raw in seen:
                continue
            try:
                UUID(raw)
            except ValueError:
                continue
            seen.add(raw)
            ids.append(UUID(raw))
    return ids


def citation_context(answer: str, cite_id: UUID, window: int = 280) -> str:
    """Text before a citation token in the model answer."""
    cid = str(cite_id)
    for match in CITE_INLINE_PATTERN.finditer(answer):
        cited = match.group(1) or match.group(3) or match.group(4)
        if cited and cited.lower() == cid.lower():
            start = max(0, match.start() - window)
            return answer[start : match.start()]
    return answer[-window:]
