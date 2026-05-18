"""
Transcript pipeline integration tests.

Run: python -m backend.workers.transcripts.test_transcripts
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)
TEST_TICKER = "AAPL"
TEST_RESULTS: dict[str, bool] = {}


def _pass(name: str, ok: bool, detail: str = "") -> None:
    TEST_RESULTS[name] = ok
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}")
    if detail and not ok:
        print(f"         {detail}")


async def run_tests() -> int:
    from sqlalchemy import select

    from backend.app.database import AsyncSessionLocal, engine
    from backend.app.models import Chunk, Transcript
    from backend.app.pinecone_client import get_index
    from backend.app.rag.pipeline import embed_question, run_rag_query
    from backend.workers.transcripts.processor import process_transcript
    from backend.workers.transcripts.scraper import get_transcript_urls_async, scrape_transcript

    print("\n--- Transcript tests ---\n")

    # Test 1
    urls = await get_transcript_urls_async(TEST_TICKER)
    data = None
    if urls:
        import httpx

        from backend.workers.transcripts.scraper import USER_AGENT, _fetch_html

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT}, timeout=60.0
        ) as client:
            html = await _fetch_html(client, urls[0])
        data = scrape_transcript(urls[0], TEST_TICKER, html=html)

    _pass(
        "Test 1 — Scrape AAPL transcript",
        data is not None and len(data.raw_text or "") >= 1000,
        f"urls={len(urls)} len={len(data.raw_text) if data else 0}",
    )

    if not data:
        return 1

    from backend.workers.transcripts.scraper import _store_transcript

    transcript_id = await _store_transcript(data)
    _pass("Test 1b — Store transcript row", transcript_id is not None)

    # Test 2
    proc = await process_transcript(UUID(str(transcript_id)), data=data)
    async with AsyncSessionLocal() as session:
        chunk_count = len(
            list(
                (
                    await session.execute(
                        select(Chunk).where(
                            Chunk.transcript_id == transcript_id,
                            Chunk.source_type == "transcript",
                        )
                    )
                ).scalars().all()
            )
        )
    index = get_index()
    query_vec = await embed_question("iPhone revenue management commentary")
    pine = index.query(
        vector=query_vec,
        top_k=5,
        filter={"ticker": {"$eq": TEST_TICKER}, "source_type": {"$eq": "transcript"}},
        include_metadata=True,
    )
    pine_ok = any(
        (m.metadata or {}).get("source_type") == "transcript" for m in (pine.matches or [])
    )
    _pass(
        "Test 2 — Chunk + embed transcript",
        proc.get("success") and chunk_count > 0 and pine_ok,
        str(proc),
    )

    # Test 3
    _pass(
        "Test 3 — Pinecone transcript metadata",
        pine_ok,
        f"matches={len(pine.matches or [])}",
    )

    # Test 4
    rag = await run_rag_query(
        question="What did Apple management say about iPhone revenue on the last earnings call?",
        ticker=TEST_TICKER,
        user_id=UUID(int=0),
        source_types=["transcript"],
        use_cache=False,
    )
    _pass(
        "Test 4 — RAG transcript question",
        bool(rag.get("answer")) and rag.get("chunks_retrieved", 0) > 0,
        (rag.get("answer") or "")[:120],
    )

    # Test 5
    rag_all = await run_rag_query(
        question="Summarize recent Apple risks from filings and management commentary on the last call.",
        ticker=TEST_TICKER,
        user_id=UUID(int=0),
        source_types=["filing", "transcript"],
        use_cache=False,
    )
    _pass(
        "Test 5 — RAG filings + transcripts",
        bool(rag_all.get("answer")) and rag_all.get("chunks_retrieved", 0) > 0,
        f"retrieved={rag_all.get('chunks_retrieved')}",
    )

    await engine.dispose()
    failed = sum(1 for ok in TEST_RESULTS.values() if not ok)
    print(f"\n{len(TEST_RESULTS) - failed}/{len(TEST_RESULTS)} passed\n")
    return failed


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if not os.getenv("VOYAGE_API_KEY") or not os.getenv("ANTHROPIC_API_KEY"):
        print("Set VOYAGE_API_KEY and ANTHROPIC_API_KEY in .env")
        sys.exit(1)
    failed = asyncio.run(run_tests())
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
