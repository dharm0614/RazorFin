"""
Integration test for the RazorFin RAG pipeline (20 questions + cache check).

Requires Phase 4 data: chunks in PostgreSQL and Pinecone for at least one ticker.
"""

from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from typing import Any

from sqlalchemy import func, select

from backend.app.database import AsyncSessionLocal, engine
from backend.app.models import Chunk
from backend.app.rag.cache import get_cached_response, invalidate_cache
from backend.app.rag.pipeline import embed_question, run_rag_query

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

TEST_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")

QUESTIONS: list[str] = [
    "What is the company's primary business.",
    "What were the main risk factors disclosed.",
    "Did the company mention any going concern issues.",
    "What was discussed in the management discussion and analysis section.",
    "Are there any significant legal proceedings disclosed.",
    "What did the company say about its financial condition.",
    "Were there any changes to accounting policies.",
    "What controls and procedures were discussed.",
    "Did the company disclose any material weaknesses.",
    "What properties does the company own or lease.",
    "Were there any significant changes in the business this period.",
    "What executive officers are disclosed.",
    "Are there any related party transactions mentioned.",
    "What are the company's main sources of revenue.",
    "Did the company discuss any debt or credit facilities.",
    "What market risks does the company face.",
    "Are there any contingent liabilities disclosed.",
    "What did the company say about future outlook or guidance.",
    "Were there any significant events after the reporting period.",
    "What are the main differences you can identify compared to a typical filing.",
]


async def _resolve_ticker() -> str:
    async with AsyncSessionLocal() as session:
        row = await session.execute(
            select(Chunk.ticker, func.count())
            .group_by(Chunk.ticker)
            .order_by(func.count().desc())
            .limit(1)
        )
        result = row.first()
    if result is None:
        raise RuntimeError("No chunks in PostgreSQL — run Phase 4 processing first.")
    ticker, count = result
    print(f"Using ticker {ticker!r} ({count} chunks in database)\n")
    return ticker


def _valid_offsets(receipts: list[dict[str, Any]]) -> bool:
    if not receipts:
        return False
    for receipt in receipts:
        start = receipt.get("sentence_char_start", receipt.get("char_start"))
        end = receipt.get("sentence_char_end", receipt.get("char_end"))
        if not isinstance(start, int) or not isinstance(end, int):
            return False
        if end <= start:
            return False
    return True


def _has_citations(answer: str, chunks_cited: int) -> bool:
    return chunks_cited > 0 and "CITE:" in answer


async def _run_question(
    number: int,
    question: str,
    ticker: str,
    *,
    use_cache: bool = True,
) -> dict[str, Any]:
    result = await run_rag_query(
        question=question,
        ticker=ticker,
        user_id=TEST_USER_ID,
        filing_type=None,
        use_cache=use_cache,
    )
    passed = _has_citations(result["answer"], result["chunks_cited"]) and _valid_offsets(
        result.get("receipts", [])
    )
    answer_preview = (result["answer"] or "")[:200].replace("\n", " ")
    if len(result["answer"] or "") > 200:
        answer_preview += "…"

    print(f"Q{number:02d}: {question}")
    print(f"     Answer: {answer_preview}")
    print(
        f"     Retrieved: {result['chunks_retrieved']} | "
        f"Cited: {result['chunks_cited']} | "
        f"Offsets: {'valid' if _valid_offsets(result.get('receipts', [])) else 'INVALID'} | "
        f"{'PASS' if passed else 'FAIL'}"
    )
    if result.get("from_cache"):
        sim = result.get("cache_similarity")
        extra = f" (similarity={sim:.3f})" if sim is not None else ""
        print(f"     [served from cache{extra}]")
    print()
    return {**result, "passed": passed}


async def main() -> None:
    print("=" * 60)
    print("RazorFin RAG pipeline integration test (20 questions)")
    print("=" * 60 + "\n")

    ticker = await _resolve_ticker()
    await invalidate_cache(ticker)

    results: list[dict[str, Any]] = []

    # Question 1 — first call (cache miss expected on store)
    first_q = QUESTIONS[0]
    print("--- Cache test: question 1 (first call) ---")
    r1 = await _run_question(1, first_q, ticker, use_cache=True)
    results.append(r1)

    # Question 1 again — should hit cache
    print("--- Cache test: question 1 (second call, identical) ---")
    vector = await embed_question(first_q)
    cached_probe = await get_cached_response(vector, ticker)
    if cached_probe is not None:
        print("CACHE HIT (probe before second run_rag_query)")
    else:
        print("CACHE MISS (probe — unexpected before second call)")

    r1b = await run_rag_query(
        question=first_q,
        ticker=ticker,
        user_id=TEST_USER_ID,
        use_cache=True,
    )
    if r1b.get("from_cache"):
        print("CACHE HIT\n")
    else:
        print("CACHE MISS\n")
    # Do not count duplicate in pass tally

    # Questions 2–20
    for i, question in enumerate(QUESTIONS[1:], start=2):
        results.append(await _run_question(i, question, ticker, use_cache=False))

    passed = sum(1 for r in results if r.get("passed"))
    total = len(results)
    avg_retrieved = sum(r["chunks_retrieved"] for r in results) / total
    avg_cited = sum(r["chunks_cited"] for r in results) / total
    reliability = 100.0 * passed / total

    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  Questions passed:        {passed} / {total}")
    print(f"  Avg chunks retrieved:    {avg_retrieved:.1f}")
    print(f"  Avg chunks cited:        {avg_cited:.1f}")
    print(f"  Citation reliability:    {reliability:.1f}%")
    print("=" * 60 + "\n")

    await engine.dispose()
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    asyncio.run(main())
