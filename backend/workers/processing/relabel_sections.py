"""
Re-apply section detection to existing chunks using updated heading patterns.

Re-parses the filing through LlamaParse to recover cleaned markdown (char offsets
are relative to that text), then updates chunk.section_name in PostgreSQL and
section_name metadata in Pinecone.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections import Counter
from uuid import UUID

from sqlalchemy import select, update

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Chunk, Filing
from backend.app.pinecone_client import get_index
from backend.workers.processing.filing_processor import (
    parse_with_llamaparse,
    section_name_at,
)


async def relabel_filing_sections(filing_id: UUID) -> Counter[str]:
    llamaparse_key = os.getenv("LLAMAPARSE_API_KEY", "").strip()
    if not llamaparse_key:
        raise RuntimeError("LLAMAPARSE_API_KEY is not set")

    async with AsyncSessionLocal() as session:
        filing = await session.get(Filing, filing_id)
        if filing is None:
            raise ValueError(f"Filing {filing_id} not found")
        if not filing.raw_text:
            raise ValueError(f"Filing {filing_id} has no raw_text")

        result = await session.execute(
            select(Chunk)
            .where(Chunk.filing_id == filing_id)
            .order_by(Chunk.chunk_index)
        )
        chunks = list(result.scalars().all())

    if not chunks:
        raise ValueError(f"No chunks found for filing {filing_id}")

    print(f"Re-parsing filing {filing_id} ({filing.ticker}) via LlamaParse…")
    cleaned_text = await parse_with_llamaparse(filing.raw_text, llamaparse_key)
    print(f"Cleaned text: {len(cleaned_text):,} characters, {len(chunks)} chunks")

    counts: Counter[str] = Counter()
    index = get_index()
    pinecone_updates = 0

    async with AsyncSessionLocal() as session:
        for chunk in chunks:
            char_pos = chunk.char_start if chunk.char_start is not None else 0
            section = section_name_at(cleaned_text, char_pos)
            counts[section] += 1

            await session.execute(
                update(Chunk)
                .where(Chunk.id == chunk.id)
                .values(section_name=section)
            )

            if chunk.embedding_stored:
                try:
                    index.update(
                        id=str(chunk.id),
                        set_metadata={"section_name": section},
                    )
                    pinecone_updates += 1
                except Exception as exc:
                    print(f"  Pinecone update failed for chunk {chunk.chunk_index}: {exc}")

        await session.commit()

    print(f"Pinecone metadata updated for {pinecone_updates} vectors")
    return counts


async def _latest_complete_filing() -> Filing | None:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Filing)
            .where(Filing.processing_status == "complete")
            .order_by(Filing.filed_at.desc().nulls_last())
            .limit(1)
        )
        return result.scalar_one_or_none()


async def main() -> None:
    filing_id_str = os.getenv("RAZORFIN_FILING_ID", "").strip()
    if filing_id_str:
        filing_id = UUID(filing_id_str)
    else:
        filing = await _latest_complete_filing()
        if filing is None:
            print("No complete filings found.")
            sys.exit(1)
        filing_id = filing.id
        print(f"Using latest complete filing: {filing_id} ({filing.ticker})")

    counts = await relabel_filing_sections(filing_id)

    print("\n" + "=" * 50)
    print("CHUNK COUNTS BY SECTION")
    print("=" * 50)
    for section, count in counts.most_common():
        print(f"  {section:45} {count:>5}")
    print("=" * 50)
    print(f"  {'TOTAL':45} {sum(counts.values()):>5}")
    general = counts.get("General", 0)
    print(f"\n  General: {general} ({100 * general / sum(counts.values()):.1f}%)")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
