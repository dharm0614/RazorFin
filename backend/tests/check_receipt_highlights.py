#!/usr/bin/env python3
"""Check that a highlighted chunk slice equals the stored receipt sentence.

Reads a few chat_messages.receipts rows and the chunk they point at.
Does not write. Also runs two in-memory cases: a sentence that sits inside
a chunk whose document offset is not zero, and a sentence that crosses a
chunk boundary.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_ROOT / ".env", override=True)


def _preview(text: str, limit: int = 70) -> str:
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def _synthetic() -> int:
    from backend.app.rag.highlight_span import chunk_highlight_range, display_chunk_span

    failures = 0
    print("synthetic: sentence inside a chunk with a non-zero document offset")
    text = "prefix. The cited sentence is here. tail"
    sentence = "The cited sentence is here."
    local = text.find(sentence)
    doc_base = 1000
    sent_start = doc_base + local
    sent_end = sent_start + len(sentence)
    span = chunk_highlight_range(len(text), doc_base, doc_base + len(text), sent_start, sent_end)
    relative = "" if span is None else text[span[0] : span[1]]
    direct = text[sent_start:sent_end]
    relative_ok = relative == sentence
    print(f"  relative slice equals sentence: {relative_ok}")
    print(f"  document offsets applied directly to the chunk: {direct == sentence}")
    print(f"  preview: {_preview(relative)!r}")
    if not relative_ok:
        failures += 1

    print("synthetic: sentence crosses a chunk boundary")
    # Document [90, 160). This chunk is document [100, 150).
    sentence = ("A" * 10) + ("B" * 50) + ("C" * 10)
    chunk_text = "B" * 50
    span = chunk_highlight_range(len(chunk_text), 100, 150, 90, 160)
    overlap = "" if span is None else chunk_text[span[0] : span[1]]
    expected = sentence[10:60]
    overlap_ok = overlap == expected
    print(f"  in-chunk slice equals the overlapping portion: {overlap_ok}")
    print(f"  in-chunk slice equals the full sentence: {overlap == sentence}")
    if not overlap_ok:
        failures += 1

    cited = "The cited sentence is here."
    raw = f"\n\n{cited}  "
    shown, shown_start, shown_end = display_chunk_span(raw, doc_base, doc_base + len(raw))
    shown_sentence_start = doc_base + raw.find(cited)
    shown_sentence_end = shown_sentence_start + len(cited)
    shown_span = chunk_highlight_range(
        len(shown), shown_start, shown_end, shown_sentence_start, shown_sentence_end
    )
    shown_slice = "" if shown_span is None else shown[shown_span[0] : shown_span[1]]
    shown_ok = shown_slice == cited
    print("synthetic: same sentence after the content payload strips the chunk")
    print(f"  stripped slice equals sentence: {shown_ok}")
    if not shown_ok:
        failures += 1
    return failures


def _covers_whole_chunk(receipt: dict, chunk_start, chunk_end, raw: str) -> bool:
    sentence = receipt.get("sentence_text") or ""
    try:
        sent_start = int(receipt["sentence_char_start"])
        sent_end = int(receipt["sentence_char_end"])
    except (KeyError, TypeError, ValueError):
        return False
    if chunk_start is None or chunk_end is None:
        return False
    return (
        sent_start == int(chunk_start)
        and sent_end == int(chunk_end)
        and sentence != raw
    )


async def _stored() -> int:
    from sqlalchemy import select

    from backend.app.database import AsyncSessionLocal
    from backend.app.models import ChatMessage, Chunk
    from backend.app.rag.highlight_span import chunk_highlight_range, display_chunk_span

    failures = 0
    checked = 0
    fallbacks = 0
    print("stored receipts")

    async with AsyncSessionLocal() as db:
        messages = (
            await db.execute(
                select(ChatMessage)
                .where(ChatMessage.role == "assistant", ChatMessage.receipts.isnot(None))
                .order_by(ChatMessage.created_at.desc())
                .limit(40)
            )
        ).scalars().all()

        seen: set[str] = set()
        for message in messages:
            rows = message.receipts if isinstance(message.receipts, list) else []
            for receipt in rows:
                if checked >= 6:
                    break
                if not isinstance(receipt, dict):
                    continue
                chunk_id = receipt.get("chunk_id")
                sentence = receipt.get("sentence_text") or ""
                if not chunk_id or not sentence:
                    continue
                if chunk_id in seen:
                    continue
                try:
                    sent_start = int(receipt["sentence_char_start"])
                    sent_end = int(receipt["sentence_char_end"])
                    chunk_uuid = UUID(str(chunk_id))
                except (KeyError, TypeError, ValueError):
                    continue

                chunk = await db.scalar(select(Chunk).where(Chunk.id == chunk_uuid))
                if chunk is None or not chunk.raw_text:
                    continue
                seen.add(str(chunk_id))
                raw = chunk.raw_text
                if _covers_whole_chunk(receipt, chunk.char_start, chunk.char_end, raw):
                    fallbacks += 1
                    if fallbacks == 1:
                        print(
                            "  skipped a whole-chunk offset fallback "
                            "(sentence text is not the highlighted range)"
                        )
                    continue
                if sentence not in raw:
                    continue

                span = chunk_highlight_range(
                    len(raw), chunk.char_start, chunk.char_end, sent_start, sent_end
                )
                relative = "" if span is None else raw[span[0] : span[1]]
                shown, shown_start, shown_end = display_chunk_span(
                    raw, chunk.char_start, chunk.char_end
                )
                shown_span = chunk_highlight_range(
                    len(shown), shown_start, shown_end, sent_start, sent_end
                )
                shown_slice = "" if shown_span is None else shown[shown_span[0] : shown_span[1]]
                raw_ok = relative == sentence
                shown_ok = shown_slice == sentence
                checked += 1
                ticker = receipt.get("ticker") or chunk.ticker or ""
                section = receipt.get("section_name") or chunk.section_name or ""
                print(
                    f"  {checked}. {ticker} {section} "
                    f"char_start={chunk.char_start} "
                    f"raw={raw_ok} stripped={shown_ok}"
                )
                print(f"     {_preview(relative)!r}")
                if not raw_ok or not shown_ok:
                    failures += 1
            if checked >= 6:
                break

        print(f"  chat receipts checked: {checked}")

        chunks = (
            await db.execute(
                select(Chunk)
                .where(
                    Chunk.char_start.isnot(None),
                    Chunk.char_start > 0,
                    Chunk.raw_text.isnot(None),
                )
                .order_by(Chunk.char_start.desc())
                .limit(8)
            )
        ).scalars().all()
        from backend.app.rag.receipts import build_receipts_from_chunks

        built = await build_receipts_from_chunks([c.id for c in chunks], list(chunks))
        print("receipts built from stored chunks with char_start > 0")
        built_checked = 0
        for receipt in built:
            if built_checked >= 4:
                break
            sentence = receipt.get("sentence_text") or ""
            raw = receipt.get("chunk_raw_text") or ""
            if not sentence or sentence not in raw:
                continue
            try:
                sent_start = int(receipt["sentence_char_start"])
                sent_end = int(receipt["sentence_char_end"])
            except (KeyError, TypeError, ValueError):
                continue
            span = chunk_highlight_range(
                len(raw), receipt.get("char_start"), receipt.get("char_end"), sent_start, sent_end
            )
            relative = "" if span is None else raw[span[0] : span[1]]
            shown, shown_start, shown_end = display_chunk_span(
                raw, receipt.get("char_start"), receipt.get("char_end")
            )
            shown_span = chunk_highlight_range(
                len(shown), shown_start, shown_end, sent_start, sent_end
            )
            shown_slice = "" if shown_span is None else shown[shown_span[0] : shown_span[1]]
            direct = raw[sent_start:sent_end]
            raw_ok = relative == sentence
            shown_ok = shown_slice == sentence
            built_checked += 1
            print(
                f"  {built_checked}. {receipt.get('ticker') or ''} {receipt.get('section_name') or ''} "
                f"char_start={receipt.get('char_start')} "
                f"raw={raw_ok} stripped={shown_ok} "
                f"direct={direct == sentence}"
            )
            print(f"     {_preview(relative)!r}")
            if not raw_ok or not shown_ok:
                failures += 1

    if checked == 0 and built_checked == 0:
        print("  no stored receipts whose sentence is inside the chunk text")
        return 1
    print(f"  built receipts checked: {built_checked}")
    return failures


async def main() -> int:
    failures = _synthetic()
    try:
        failures += await _stored()
    except Exception as exc:
        print(f"stored receipts: could not read the database ({type(exc).__name__}: {exc})")
        return 1
    if failures:
        print(f"FAILED ({failures})")
        return 1
    print("All highlight checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
