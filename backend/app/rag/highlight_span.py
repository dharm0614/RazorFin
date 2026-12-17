"""Map document sentence offsets onto the chunk string that is displayed.

The mobile copy of this math is mobile/utils/chunkHighlightRange.ts.
Keep the two implementations in step.
"""

from __future__ import annotations


def chunk_highlight_range(
    text_length: int,
    chunk_char_start: int | None,
    chunk_char_end: int | None,
    sentence_char_start: int,
    sentence_char_end: int,
) -> tuple[int, int] | None:
    """Return [start, end) indexes into a chunk string.

    Sentence offsets are document coordinates (chunk.char_start plus the index
    inside the chunk). A sentence that crosses a chunk boundary contributes
    only the overlap that falls inside this chunk. No overlap returns None.
    A missing chunk start is treated as 0, which matches receipts whose
    offsets were already computed against the chunk string itself.
    """
    if text_length <= 0:
        return None
    doc_start = 0 if chunk_char_start is None else chunk_char_start
    doc_end = doc_start + text_length if chunk_char_end is None else chunk_char_end
    overlap_start = max(sentence_char_start, doc_start)
    overlap_end = min(sentence_char_end, doc_end)
    if overlap_end <= overlap_start:
        return None
    start = max(0, min(overlap_start - doc_start, text_length))
    end = max(start, min(overlap_end - doc_start, text_length))
    if end <= start:
        return None
    return start, end


def display_chunk_span(
    raw_text: str | None,
    char_start: int | None,
    char_end: int | None,
) -> tuple[str, int | None, int | None]:
    """Strip a chunk the way the content payload does, and shift its offsets.

    Receipt sentence offsets are indexes into the unstripped chunk. Leading or
    trailing whitespace removed for display has to move char_start / char_end
    by the same amount, or the highlight lands on the wrong characters.
    """
    raw = raw_text or ""
    lead = len(raw) - len(raw.lstrip())
    trail = len(raw) - len(raw.rstrip())
    text = raw.strip()
    if char_start is None:
        return text, None, None
    start = char_start + lead
    if char_end is None:
        return text, start, None
    end = char_end - trail
    if end < start:
        end = start
    return text, start, end
