"""Context-aware chat: supplementary Pinecone evidence + full Claude knowledge."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator, Optional, Sequence
from uuid import UUID

from sqlalchemy import desc, select

from backend.app.models import Chunk, Transcript
from backend.app.rag.chat_messages import build_current_user_message
from backend.app.rag.pipeline import (
    _call_claude,
    _parse_cited_chunk_ids,
    embed_question,
    retrieve_relevant_chunks,
    stream_claude,
)
from backend.app.rag.receipts import build_receipts
from backend.app.rag.system_prompt import (
    CHAT_SYSTEM_PROMPT,
    COMPARISON_SYSTEM_PROMPT,
    WATCHLIST_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)

_PRE_BRIEF_PHRASES = (
    "pre brief",
    "pre-brief",
    "pre earnings",
    "pre-earnings",
    "earnings brief",
    "the brief",
)

from backend.app.rag.citations import CITE_INLINE_PATTERN, parse_cited_ids_from_answer

_QUERY_EXPANSIONS: dict[str, str] = {
    "earnings per share": (
        "earnings per share EPS diluted net income per share quarterly financial results "
        "income statement"
    ),
    "eps": "earnings per share EPS diluted net income per share quarterly results",
    "revenue": "revenue net sales total revenue quarterly annual financial results",
    "profit": "net income profit earnings operating income margin",
    "guidance": (
        "guidance outlook forward looking expects anticipates fiscal year management commentary"
    ),
    "risk": "risk factors risks uncertainties challenges material adverse",
    "risk factors": "risk factors Item 1A uncertainties material adverse changes",
    "insider": (
        "insider transactions Form 4 officer director purchase sale beneficial ownership"
    ),
    "pre brief": "earnings guidance management outlook quarterly results forward looking",
    "summary": "overview highlights key results management discussion analysis",
    "cash": "cash flow operations free cash flow capital expenditure liquidity",
    "debt": "debt long term liabilities borrowings credit facility balance sheet",
    "growth": "growth revenue increase year over year quarterly comparison",
    "margin": "gross margin operating margin profit margin percentage",
    "buyback": "share repurchase buyback common stock returned shareholders capital allocation",
}


@dataclass
class PreparedChat:
    system_prompt: str
    user_message: str
    chunks: list[Chunk]
    chunks_retrieved: int
    ticker: str
    instant_answer: Optional[str] = None
    conversation_history: Optional[Sequence[dict[str, str]]] = None


def build_search_query(
    question: str,
    context_type: Optional[str],
    context_data: Optional[dict[str, Any]],
    ticker: Optional[str],
) -> str:
    q_lower = question.lower().strip()
    t = (ticker or (context_data or {}).get("ticker") or "").upper()
    company = (context_data or {}).get("company_name") or t

    expanded = question
    for key, expansion in _QUERY_EXPANSIONS.items():
        if key in q_lower:
            expanded = f"{question} {expansion}"
            break

    if context_type == "pre_earnings_brief" or any(p in q_lower for p in _PRE_BRIEF_PHRASES):
        return (
            f"{company} {t} pre-earnings brief management guidance risk factors "
            f"insider activity upcoming earnings quarterly results SEC filing {expanded}"
        )

    if context_type == "alert_detail":
        alert_type = (context_data or {}).get("alert_type") or "material change"
        return (
            f"{company} {t} {alert_type} filing change risk disclosure "
            f"management discussion {expanded}"
        )

    if context_type == "company_profile":
        return (
            f"{company} {t} SEC filing earnings health score insider activity "
            f"recent alerts {expanded}"
        )

    if context_type == "portfolio":
        holdings = (context_data or {}).get("holdings") or []
        tickers = " ".join(
            str(h.get("ticker", "")).upper()
            for h in holdings
            if isinstance(h, dict) and h.get("ticker")
        )
        return f"portfolio holdings {tickers} SEC filings earnings {expanded}"

    if context_type == "watchlist":
        holdings = (context_data or {}).get("holdings") or []
        tickers = " ".join(
            str(h.get("ticker", "")).upper()
            for h in holdings
            if isinstance(h, dict) and h.get("ticker")
        )
        return f"watchlist research {tickers} SEC filings earnings investment evaluation {expanded}"

    if context_type in ("comparison", "compare"):
        compare_tickers = (context_data or {}).get("tickers") or (context_data or {}).get(
            "compare_tickers"
        ) or []
        tickers = " ".join(str(t).upper() for t in compare_tickers if t)
        return f"compare companies {tickers} profitability valuation margins insider SEC filings {expanded}"

    if t:
        return f"{company} {t} {expanded}"

    return expanded


async def fetch_supporting_chunks(
    question: str,
    ticker: str,
    context_type: Optional[str] = None,
    context_data: Optional[dict[str, Any]] = None,
    filing_type: Optional[str] = None,
    filing_id: Optional[str] = None,
    source_types: Optional[Sequence[str]] = None,
) -> tuple[list[Chunk], int]:
    """
    Best-effort Pinecone retrieval for supplementary evidence.
    Never raises — empty results are fine; Claude answers from full knowledge.
    """
    try:
        search_query = build_search_query(question, context_type, context_data, ticker)
        question_vector = await embed_question(search_query)
        return await retrieve_relevant_chunks(
            question_vector,
            ticker.upper(),
            filing_type=filing_type,
            filing_id=filing_id,
            source_types=source_types,
        )
    except Exception:
        logger.warning(
            "Pinecone search failed for %s — continuing without filing context",
            ticker,
            exc_info=True,
        )
        return [], 0


async def fetch_portfolio_chunks(
    question: str,
    portfolio_tickers: list[str],
    context_data: Optional[dict[str, Any]] = None,
    source_types: Optional[Sequence[str]] = None,
    per_ticker_limit: int = 4,
    context_type: str = "portfolio",
) -> tuple[list[Chunk], int]:
    """Retrieve filing excerpts across multiple tickers (portfolio, watchlist, comparison)."""
    all_chunks: list[Chunk] = []
    total_matches = 0
    for t in portfolio_tickers[:6]:
        chunks, count = await fetch_supporting_chunks(
            question=question,
            ticker=t,
            context_type=context_type,
            context_data=context_data,
            source_types=source_types,
        )
        total_matches += count
        all_chunks.extend(chunks[:per_ticker_limit])
    return all_chunks, total_matches


async def prepare_chat(
    question: str,
    ticker: Optional[str] = None,
    context_type: Optional[str] = None,
    context_data: Optional[dict[str, Any]] = None,
    conversation_history: Optional[Sequence[dict[str, str]]] = None,
    filing_type: Optional[str] = None,
    filing_id: Optional[str] = None,
    source_types: Optional[Sequence[str]] = None,
    user_id: Optional[UUID] = None,
    db: Optional[Any] = None,
) -> PreparedChat:
    """Build prompts: always answer from Claude knowledge; filings are supplementary."""
    from sqlalchemy.ext.asyncio import AsyncSession

    from backend.app.comparison_context import build_comparison_context
    from backend.app.portfolio_context import build_portfolio_context
    from backend.app.watchlist_context import build_watchlist_context

    is_portfolio = context_type == "portfolio" or (ticker or "").upper() == "PORTFOLIO"
    is_watchlist = context_type == "watchlist" or (ticker or "").upper() == "WATCHLIST"
    is_comparison = context_type in ("comparison", "compare") or (ticker or "").upper() == "COMPARE"
    ticker_upper = (ticker or "").strip().upper()
    if not ticker_upper and context_data:
        ticker_upper = str(context_data.get("ticker") or "").strip().upper()

    portfolio_context = ""
    portfolio_tickers: list[str] = []
    system_prompt = CHAT_SYSTEM_PROMPT

    if is_comparison and context_data:
        portfolio_context, portfolio_tickers = build_comparison_context(context_data)
        system_prompt = COMPARISON_SYSTEM_PROMPT
        if len(portfolio_tickers) < 2:
            return PreparedChat(
                system_prompt=system_prompt,
                user_message="",
                chunks=[],
                chunks_retrieved=0,
                ticker="COMPARE",
                instant_answer=(
                    "Select at least two companies to compare, then I can analyze them side by side."
                ),
            )
        ticker_upper = "COMPARE"
        chunks, match_count = await fetch_portfolio_chunks(
            question=question,
            portfolio_tickers=portfolio_tickers,
            context_data=context_data,
            source_types=source_types,
            context_type="comparison",
        )
    elif is_watchlist and db is not None and isinstance(db, AsyncSession) and user_id:
        portfolio_context, portfolio_tickers = await build_watchlist_context(db, user_id)
        system_prompt = WATCHLIST_SYSTEM_PROMPT
        if not portfolio_tickers:
            return PreparedChat(
                system_prompt=system_prompt,
                user_message="",
                chunks=[],
                chunks_retrieved=0,
                ticker="WATCHLIST",
                instant_answer=(
                    "Bookmark companies to your watchlist first, then I can help you "
                    "research whether they're worth investing in."
                ),
            )
        ticker_upper = "WATCHLIST"
        chunks, match_count = await fetch_portfolio_chunks(
            question=question,
            portfolio_tickers=portfolio_tickers,
            context_data=context_data,
            source_types=source_types,
        )
    elif is_portfolio and db is not None and isinstance(db, AsyncSession) and user_id:
        portfolio_context, portfolio_tickers = await build_portfolio_context(db, user_id)
        if not portfolio_tickers:
            return PreparedChat(
                system_prompt=CHAT_SYSTEM_PROMPT,
                user_message="",
                chunks=[],
                chunks_retrieved=0,
                ticker="PORTFOLIO",
                instant_answer=(
                    "Add companies to your portfolio first, then I can answer questions "
                    "about your holdings."
                ),
            )
        ticker_upper = "PORTFOLIO"
        chunks, match_count = await fetch_portfolio_chunks(
            question=question,
            portfolio_tickers=portfolio_tickers,
            context_data=context_data,
            source_types=source_types,
        )
    else:
        if not ticker_upper:
            return PreparedChat(
                system_prompt=CHAT_SYSTEM_PROMPT,
                user_message="",
                chunks=[],
                chunks_retrieved=0,
                ticker="",
                instant_answer=(
                    "Please select a company to ask about, or open a company screen first."
                ),
            )

        chunks, match_count = await fetch_supporting_chunks(
            question=question,
            ticker=ticker_upper,
            context_type=context_type,
            context_data=context_data,
            filing_type=filing_type,
            filing_id=filing_id,
            source_types=source_types or ["filing", "transcript", "insider"],
        )

        if (
            context_type == "pre_earnings_brief"
            and db is not None
            and isinstance(db, AsyncSession)
        ):
            latest_tr = await db.scalar(
                select(Transcript)
                .where(Transcript.ticker == ticker_upper)
                .order_by(desc(Transcript.earnings_date).nulls_last())
                .limit(1)
            )
            if latest_tr:
                tr_rows = await db.execute(
                    select(Chunk)
                    .where(Chunk.transcript_id == latest_tr.id)
                    .order_by(Chunk.chunk_index)
                    .limit(12)
                )
                seen_ids = {c.id for c in chunks}
                added = 0
                for tc in tr_rows.scalars().all():
                    if tc.id not in seen_ids:
                        chunks.append(tc)
                        seen_ids.add(tc.id)
                        added += 1
                match_count += added

    company_context = ""
    if not is_portfolio and not is_watchlist and not is_comparison:
        try:
            from backend.services.company_enrichment import (
                enrich_company_completely,
                get_complete_company_context,
            )

            company_context = await get_complete_company_context(ticker_upper)
            if not company_context:
                asyncio.create_task(enrich_company_completely(ticker_upper))
                company_context = (
                    f"NOTE: Structured FMP financial data for {ticker_upper} is being "
                    f"fetched in the background. Use your financial knowledge for now; "
                    f"cite figures as approximate if not from filings below.\n"
                )
        except Exception:
            logger.warning(
                "Company enrichment context unavailable for %s",
                ticker_upper,
                exc_info=True,
            )

    user_message = build_current_user_message(
        question=question,
        ticker=ticker_upper
        if not is_portfolio and not is_watchlist and not is_comparison
        else None,
        context_type=context_type,
        context_data=context_data,
        chunks=chunks,
        company_context=company_context,
        portfolio_context=portfolio_context,
    )

    return PreparedChat(
        system_prompt=system_prompt,
        user_message=user_message,
        chunks=chunks,
        chunks_retrieved=match_count,
        ticker=ticker_upper,
        conversation_history=conversation_history,
    )


def parse_cited_ids_from_answer_full(answer: str) -> list[UUID]:
    """Extract all cited UUIDs (inline + legacy patterns)."""
    ids = parse_cited_ids_from_answer(answer)
    for cid in _parse_cited_chunk_ids(answer):
        if cid not in ids:
            ids.append(cid)
    return ids


async def finalize_chat_answer(
    answer: str,
    chunks: list[Chunk],
    match_count: int,
    ticker: str,
    question: str,
    db: Optional[Any] = None,
) -> dict[str, Any]:
    cited_ids = parse_cited_ids_from_answer_full(answer)
    try:
        receipts = await build_receipts(cited_ids, chunks, answer, db=db)
    except Exception:
        logger.exception("build_receipts failed ticker=%s", ticker)
        receipts = []
    return {
        "answer": answer,
        "receipts": receipts,
        "chunks_retrieved": match_count,
        "chunks_cited": len(cited_ids),
        "ticker": ticker,
        "question": question,
        "from_cache": False,
    }


async def stream_chat_completion(
    prepared: PreparedChat,
) -> AsyncIterator[str]:
    if prepared.instant_answer:
        yield prepared.instant_answer
        return
    async for text in stream_claude(
        prepared.system_prompt,
        prepared.user_message,
        conversation_history=prepared.conversation_history,
    ):
        yield text


async def run_contextual_rag_query(
    question: str,
    user_id: UUID,
    ticker: Optional[str] = None,
    context_type: Optional[str] = None,
    context_data: Optional[dict[str, Any]] = None,
    conversation_history: Optional[Sequence[dict[str, str]]] = None,
    filing_type: Optional[str] = None,
    filing_id: Optional[str] = None,
    source_types: Optional[Sequence[str]] = None,
    db: Optional[Any] = None,
) -> dict[str, Any]:
    prepared = await prepare_chat(
        question=question,
        ticker=ticker,
        context_type=context_type,
        context_data=context_data,
        conversation_history=conversation_history,
        filing_type=filing_type,
        filing_id=filing_id,
        source_types=source_types,
        user_id=user_id,
        db=db,
    )
    if prepared.instant_answer:
        return {
            "answer": prepared.instant_answer,
            "receipts": [],
            "chunks_retrieved": prepared.chunks_retrieved,
            "chunks_cited": 0,
            "ticker": prepared.ticker,
            "question": question,
            "from_cache": False,
        }

    answer = await _call_claude(
        prepared.user_message,
        system_prompt=prepared.system_prompt,
        conversation_history=prepared.conversation_history,
    )
    return await finalize_chat_answer(
        answer,
        prepared.chunks,
        prepared.chunks_retrieved,
        prepared.ticker,
        question,
        db=db,
    )
