"""Load earnings transcript content for receipt / citation screens."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Chunk, Transcript
from backend.app.rag.highlight_span import display_chunk_span


async def transcript_content_payload(
    db: AsyncSession, transcript_id: UUID, highlight: Optional[str] = None
) -> dict:
    transcript = await db.scalar(select(Transcript).where(Transcript.id == transcript_id))
    if transcript is None:
        raise ValueError("Transcript not found")

    chunks_result = await db.execute(
        select(Chunk)
        .where(Chunk.transcript_id == transcript.id)
        .order_by(Chunk.chunk_index)
    )
    chunks = list(chunks_result.scalars().all())

    section_list: list[dict] = []
    if chunks:
        for i, c in enumerate(chunks):
            text, char_start, char_end = display_chunk_span(
                c.raw_text, c.char_start, c.char_end
            )
            if not text:
                continue
            item = {
                "text": text,
                "section": c.section_name or "prepared_remarks",
                "index": c.chunk_index if c.chunk_index is not None else i,
                "speaker_name": c.speaker_name,
            }
            if char_start is not None:
                item["char_start"] = char_start
                if char_end is not None:
                    item["char_end"] = char_end
            section_list.append(item)
    else:
        if (transcript.prepared_remarks or "").strip():
            section_list.append(
                {
                    "text": transcript.prepared_remarks.strip(),
                    "section": "prepared_remarks",
                    "index": 0,
                    "speaker_name": None,
                }
            )
        if (transcript.qa_section or "").strip():
            section_list.append(
                {
                    "text": transcript.qa_section.strip(),
                    "section": "qa_section",
                    "index": 1,
                    "speaker_name": None,
                }
            )
        raw = (transcript.raw_text or "").strip()
        if not section_list and len(raw) > 80:
            section_list.append(
                {
                    "text": raw,
                    "section": "full_transcript",
                    "index": 0,
                    "speaker_name": None,
                }
            )

    body_text = "\n\n".join(s["text"] for s in section_list)

    highlight_section: Optional[str] = None
    if highlight:
        needle = highlight.strip().lower().replace("_", " ")
        qa_aliases = ("qa", "q&a", "q and a", "question")
        for s in section_list:
            sec = s["section"].lower().replace("_", " ")
            if needle in qa_aliases and ("qa" in sec or "question" in sec):
                highlight_section = s["section"]
                break
            if needle and (needle in sec or sec.startswith(needle[: min(20, len(needle))])):
                highlight_section = s["section"]
                break
            if needle and needle[:40] in s["text"].lower():
                highlight_section = s["section"]
                break

    return {
        "transcript_id": str(transcript.id),
        "ticker": transcript.ticker,
        "company_name": transcript.company_name,
        "earnings_date": transcript.earnings_date,
        "fiscal_quarter": transcript.fiscal_quarter,
        "fiscal_year": transcript.fiscal_year,
        "call_type": transcript.call_type,
        "prepared_remarks": transcript.prepared_remarks or "",
        "qa_section": transcript.qa_section or "",
        "body_text": body_text,
        "chunks": section_list,
        "highlight_section": highlight_section,
    }
