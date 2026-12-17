"""
Integration test: run the full filing processor on the latest pending filing.

Warning: includes LlamaParse + Voyage + Pinecone for every chunk — may take a while
on large filings.
"""

from __future__ import annotations

import asyncio
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
from statistics import mean
from uuid import UUID

from sqlalchemy import select
from sqlalchemy import func as sqlfunc

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Chunk, Filing
from backend.app.pinecone_client import get_index
from backend.workers.processing.filing_processor import process_filing_record


async def _latest_processable_filing() -> Filing | None:
    """Latest filing that still needs processing (pending or previously failed)."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Filing)
            .where(Filing.processing_status.in_(("pending", "failed")))
            .order_by(Filing.filed_at.desc().nulls_last())
            .limit(1)
        )
        return result.scalar_one_or_none()


def _verify_char_offsets(cleaned_text: str, chunks: list[Chunk], sample_size: int = 5) -> tuple[bool, list[str]]:
    """Verify char_start/char_end on sample chunks."""
    messages: list[str] = []
    if len(chunks) < sample_size:
        return False, [f"Need at least {sample_size} chunks, found {len(chunks)}"]

    step = max(1, len(chunks) // sample_size)
    sample = [chunks[i] for i in range(0, len(chunks), step)][:sample_size]
    all_ok = True

    for chunk in sample:
        if chunk.char_start is None or chunk.char_end is None:
            messages.append(f"Chunk {chunk.chunk_index}: char offsets missing")
            all_ok = False
            continue
        if (
            not isinstance(chunk.char_start, int)
            or not isinstance(chunk.char_end, int)
            or chunk.char_start < 0
            or chunk.char_end <= 0
            or chunk.char_end <= chunk.char_start
        ):
            messages.append(
                f"Chunk {chunk.chunk_index}: invalid range "
                f"[{chunk.char_start}, {chunk.char_end})"
            )
            all_ok = False
            continue

        slice_text = cleaned_text[chunk.char_start : chunk.char_end]
        if slice_text != (chunk.raw_text or ""):
            messages.append(
                f"Chunk {chunk.chunk_index}: slice mismatch at "
                f"[{chunk.char_start}:{chunk.char_end}] "
                f"(slice len={len(slice_text)}, stored len={len(chunk.raw_text or '')})"
            )
            all_ok = False
        else:
            messages.append(
                f"Chunk {chunk.chunk_index}: offsets OK "
                f"[{chunk.char_start}, {chunk.char_end}) "
                f"section={chunk.section_name!r}"
            )

    return all_ok, messages


async def main() -> None:
    print("=" * 60)
    print("RazorFin filing processor integration test")
    print("=" * 60)

    filing = await _latest_processable_filing()
    if filing is None:
        print("\nNo pending or failed filings found in PostgreSQL.")
        sys.exit(1)

    if filing.processing_status == "failed":
        async with AsyncSessionLocal() as session:
            row = await session.get(Filing, filing.id)
            if row:
                row.processing_status = "pending"
                await session.commit()
        filing.processing_status = "pending"
        print("  (reset failed filing to pending for reprocessing)")

    print(
        f"\nProcessing filing:\n"
        f"  id:        {filing.id}\n"
        f"  ticker:    {filing.ticker}\n"
        f"  type:      {filing.filing_type}\n"
        f"  accession: {filing.accession_number}\n"
        f"  raw_text:  {len(filing.raw_text or ''):,} characters\n"
    )

    result = await process_filing_record(filing.id, filing.ticker)

    async with AsyncSessionLocal() as session:
        filing_row = await session.get(Filing, filing.id)
        chunk_count = await session.scalar(
            select(sqlfunc.count()).select_from(Chunk).where(Chunk.filing_id == filing.id)
        )
        chunks_result = await session.execute(
            select(Chunk)
            .where(Chunk.filing_id == filing.id)
            .order_by(Chunk.chunk_index)
        )
        chunks = list(chunks_result.scalars().all())
        embedded_count = sum(1 for c in chunks if c.embedding_stored)

    pinecone_stats = get_index().describe_index_stats()
    avg_tokens = mean(result.chunk_token_counts) if result.chunk_token_counts else 0

    print("\n" + "=" * 60)
    print("PROCESSING SUMMARY")
    print("=" * 60)
    print(f"  Success:              {result.success}")
    if result.error:
        print(f"  Error:                {result.error}")
    print(f"  Chunks created:       {result.chunks_created}")
    print(f"  Vectors stored:       {result.vectors_stored}")
    print(f"  Pinecone total vecs:  {pinecone_stats.total_vector_count:,}")
    print(f"  Avg chunk size:       {avg_tokens:.0f} tokens")
    print(f"  DB chunk rows:        {chunk_count}")
    print(f"  embedding_stored=true:{embedded_count}")
    print(f"  Filing status:        {filing_row.processing_status if filing_row else 'unknown'}")
    print(f"\n  Sections detected ({len(result.sections_detected)}):")
    for section in result.sections_detected:
        print(f"    - {section}")

    offset_ok, offset_msgs = _verify_char_offsets(result.cleaned_text, chunks)
    print(f"\n  Char offset verification ({'PASSED' if offset_ok else 'FAILED'}):")
    for msg in offset_msgs:
        print(f"    {msg}")

    print("\n" + "=" * 60)
    if (
        result.success
        and filing_row
        and filing_row.processing_status == "complete"
        and offset_ok
    ):
        print("ALL CHECKS PASSED")
        print("=" * 60 + "\n")
        await engine.dispose()
        sys.exit(0)

    print("TEST FAILED — see summary above")
    print("=" * 60 + "\n")
    await engine.dispose()
    sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
