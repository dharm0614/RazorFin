"""Receipts UI backend: map citations to sentence-level character offsets."""

from __future__ import annotations

import re
from typing import Any, Optional
from uuid import UUID

from backend.app.models import Chunk

_CITE_PATTERN = re.compile(
    r"\[CITE:([0-9a-fA-F\-]{36})\]|CITE:([0-9a-fA-F\-]{36})",
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def _split_sentences(text: str) -> list[str]:
    parts = _SENTENCE_SPLIT.split(text.strip())
    return [s.strip() for s in parts if s.strip()]


def _citation_context(answer: str, chunk_id: UUID, window: int = 280) -> str:
    """Text surrounding a citation in Claude's answer (for sentence matching)."""
    cid = str(chunk_id)
    for match in _CITE_PATTERN.finditer(answer):
        cited = match.group(1) or match.group(2)
        if cited and cited.lower() == cid.lower():
            start = max(0, match.start() - window)
            return answer[start : match.start()]
    return answer[-window:]


def _word_overlap(a: str, b: str) -> float:
    words_a = {w.lower() for w in re.findall(r"[a-zA-Z0-9']+", a) if len(w) > 2}
    words_b = {w.lower() for w in re.findall(r"[a-zA-Z0-9']+", b) if len(w) > 2}
    if not words_a or not words_b:
        return 0.0
    return len(words_a & words_b) / len(words_a | words_b)


def _sentence_offsets_in_chunk(
    chunk: Chunk, sentence: str
) -> tuple[int, int] | None:
    if not chunk.raw_text or not sentence:
        return None
    idx = chunk.raw_text.find(sentence)
    if idx < 0:
        idx = chunk.raw_text.lower().find(sentence.lower())
        if idx < 0:
            return None
        sentence = chunk.raw_text[idx : idx + len(sentence)]
    local_start = idx
    local_end = idx + len(sentence)
    base = chunk.char_start or 0
    return base + local_start, base + local_end


def _best_sentence_exact(chunk: Chunk, context: str) -> Optional[str]:
    sentences = _split_sentences(chunk.raw_text or "")
    for sentence in sorted(sentences, key=len, reverse=True):
        if len(sentence) < 12:
            continue
        if sentence in context or sentence in (context + " "):
            return sentence
        if sentence.lower() in context.lower():
            return sentence
    return None


def _best_sentence_fuzzy(chunk: Chunk, context: str) -> Optional[str]:
    sentences = _split_sentences(chunk.raw_text or "")
    if not sentences:
        return None
    return max(sentences, key=lambda s: _word_overlap(s, context))


async def build_receipts(
    cited_chunk_ids: list[UUID],
    chunks: list[Chunk],
    answer: str,
) -> list[dict[str, Any]]:
    """
    Build receipt objects for each cited chunk with sentence-level highlight offsets.
    """
    chunk_by_id = {chunk.id: chunk for chunk in chunks}
    receipts: list[dict[str, Any]] = []
    seen: set[UUID] = set()

    for chunk_id in cited_chunk_ids:
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        chunk = chunk_by_id.get(chunk_id)
        if chunk is None:
            continue

        context = _citation_context(answer, chunk_id)
        sentence = _best_sentence_exact(chunk, context)
        if sentence is None:
            sentence = _best_sentence_fuzzy(chunk, context)
        if sentence is None and chunk.raw_text:
            sentence = _split_sentences(chunk.raw_text)[0] if _split_sentences(chunk.raw_text) else chunk.raw_text[:200]

        offsets = _sentence_offsets_in_chunk(chunk, sentence or "")
        if offsets:
            sentence_char_start, sentence_char_end = offsets
        else:
            sentence_char_start = chunk.char_start or 0
            sentence_char_end = chunk.char_end or sentence_char_start

        receipts.append(
            {
                "chunk_id": str(chunk.id),
                "section_name": chunk.section_name or "General",
                "page_number": chunk.page_number or 1,
                "chunk_raw_text": chunk.raw_text or "",
                "sentence_text": sentence or "",
                "sentence_char_start": sentence_char_start,
                "sentence_char_end": sentence_char_end,
                "char_start": chunk.char_start,
                "char_end": chunk.char_end,
            }
        )

    return receipts
