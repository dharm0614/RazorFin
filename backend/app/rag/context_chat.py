"""Context-aware chat: inject screen data + Pinecone retrieval."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional, Sequence
from uuid import UUID

from backend.app.models import Chunk
from backend.app.rag.pipeline import (
    _EMPTY_ANSWER,
    _build_user_message,
    _call_claude,
    _parse_cited_chunk_ids,
    embed_question,
    retrieve_relevant_chunks,
)
from backend.app.rag.receipts import build_receipts

logger = logging.getLogger(__name__)

_PRE_BRIEF_PHRASES = (
    "pre brief",
    "pre-brief",
    "pre earnings",
    "pre-earnings",
    "earnings brief",
    "the brief",
)


def build_search_query(
    question: str,
    context_type: Optional[str],
    context_data: Optional[dict[str, Any]],
    ticker: Optional[str],
) -> str:
    """Turn vague UI language into filing-friendly search text for embeddings."""
    q_lower = question.lower().strip()
    t = (ticker or (context_data or {}).get("ticker") or "").upper()
    company = (context_data or {}).get("company_name") or t

    if context_type == "pre_earnings_brief" or any(p in q_lower for p in _PRE_BRIEF_PHRASES):
        return (
            f"{company} {t} pre-earnings brief management guidance risk factors "
            f"insider activity upcoming earnings quarterly results SEC filing"
        )

    if context_type == "alert_detail":
        alert_type = (context_data or {}).get("alert_type") or "material change"
        return (
            f"{company} {t} {alert_type} filing change risk disclosure "
            f"management discussion {question}"
        )

    if context_type == "company_profile":
        return (
            f"{company} {t} SEC filing earnings health score insider activity "
            f"recent alerts {question}"
        )

    if t:
        return f"{company} {t} {question}"

    return question


def _chunks_to_passages_text(chunks: list[Chunk]) -> str:
    if not chunks:
        return "(No additional filing passages retrieved.)"
    parts = []
    for chunk in chunks:
        header = chunk.section_name or chunk.source_type or "filing"
        parts.append(f"[{header}]\n{chunk.raw_text or ''}")
    return "\n\n---\n\n".join(parts)


def _json_context(data: Optional[dict[str, Any]]) -> str:
    if not data:
        return "{}"
    return json.dumps(data, indent=2, default=str)


def build_context_system_prompt(
    context_type: Optional[str],
    context_data: Optional[dict[str, Any]],
    ticker: Optional[str],
    chunks_text: str,
) -> str:
    t = (ticker or (context_data or {}).get("ticker") or "this company").upper()
    ctx_json = _json_context(context_data)

    if context_type == "pre_earnings_brief":
        return f"""You are RazorFin's financial intelligence assistant.

The subscriber is currently viewing the Pre-Earnings Brief for {t}. Here is the complete brief that was generated from their SEC filings and earnings transcripts:

{ctx_json}

Use this brief as your primary context when answering questions. You can also reference the additional filing passages provided below.

When the subscriber asks about the pre brief, summarize what is in it. When they ask specific questions, answer from the brief content and the filing passages. Be specific and helpful. Never say you cannot find information about the pre brief — you have it right here.

Additional filing context from SEC filings:
{chunks_text}

Cite filing passages with [CITE:chunk_id] when using them. Sources are from public SEC filings. This is not investment advice."""

    if context_type == "company_profile":
        return f"""You are RazorFin's financial intelligence assistant.

The subscriber is viewing the company profile for {t}. Here is the profile data including recent filing activity, alerts, insider summary, and health context:

{ctx_json}

Use this profile as primary context. Answer questions about the company, its filings, alerts, insider activity, and health signals using this data and the filing passages below.

Additional filing context from SEC filings:
{chunks_text}

Cite filing passages with [CITE:chunk_id] when using them. Sources are from public SEC filings. This is not investment advice."""

    if context_type == "alert_detail":
        return f"""You are RazorFin's financial intelligence assistant.

The subscriber is viewing an alert for {t}. Here is the alert content including what changed:

{ctx_json}

Explain the alert, what changed, and why it matters using this alert data and the supporting filing passages below.

Additional filing context from SEC filings:
{chunks_text}

Cite filing passages with [CITE:chunk_id] when using them. Sources are from public SEC filings. This is not investment advice."""

    ticker_line = f"The subscriber is asking about {t}." if t else ""
    return f"""You are RazorFin's financial intelligence assistant specializing in SEC filings, earnings transcripts, and insider trading data.

{ticker_line}

Answer using the filing passages below. Be conversational, specific, and cite sources.

Filing passages:
{chunks_text}

Cite filing passages with [CITE:chunk_id] when using them. Sources are from public SEC filings. This is not investment advice."""


def _format_history(
    conversation_history: Optional[Sequence[dict[str, str]]],
) -> str:
    if not conversation_history:
        return ""
    lines = ["\nPrior conversation:"]
    for turn in conversation_history[-6:]:
        role = turn.get("role", "user")
        content = (turn.get("content") or "").strip()
        if content:
            lines.append(f"{role.upper()}: {content}")
    return "\n".join(lines) + "\n"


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
) -> dict[str, Any]:
    """Context-aware RAG: inject screen data, smart Pinecone query, Claude response."""
    from backend.app.rag.pipeline import run_rag_query

    screen_context_types = {"pre_earnings_brief", "company_profile", "alert_detail"}
    has_screen_context = bool(
        context_data and context_type in screen_context_types
    )

    if not has_screen_context:
        if not ticker:
            return {
                "answer": "Please select a company to ask about, or open a company screen first.",
                "receipts": [],
                "chunks_retrieved": 0,
                "chunks_cited": 0,
                "ticker": "",
                "question": question,
                "from_cache": False,
            }
        return await run_rag_query(
            question=question,
            ticker=ticker,
            user_id=user_id,
            filing_type=filing_type,
            filing_id=filing_id,
            source_types=source_types,
        )

    ticker_upper = ticker.upper() if ticker else None
    search_query = build_search_query(question, context_type, context_data, ticker_upper)

    chunks: list[Chunk] = []
    match_count = 0

    if ticker_upper:
        try:
            question_vector = await embed_question(search_query)
            chunks, match_count = await retrieve_relevant_chunks(
                question_vector,
                ticker_upper,
                filing_type=filing_type,
                filing_id=filing_id,
                source_types=source_types,
            )
        except Exception:
            logger.exception(
                "Pinecone retrieval failed ticker=%s — continuing with screen context only",
                ticker_upper,
            )

    if not chunks and not has_screen_context:
        return {
            "answer": _EMPTY_ANSWER,
            "receipts": [],
            "chunks_retrieved": match_count,
            "chunks_cited": 0,
            "ticker": ticker_upper or "",
            "question": question,
            "from_cache": False,
        }

    if has_screen_context or context_type:
        chunks_text = _chunks_to_passages_text(chunks)
        system_prompt = build_context_system_prompt(
            context_type, context_data, ticker_upper, chunks_text
        )
        history_block = _format_history(conversation_history)
        user_message = (
            f"{history_block}\nQUESTION: {question}\n\n"
            "Answer the subscriber's question using the system context above."
        )
        answer = await _call_claude(user_message, system_prompt=system_prompt)
    else:
        answer = await _call_claude(_build_user_message(question, chunks))

    cited_ids = _parse_cited_chunk_ids(answer)
    receipts = await build_receipts(cited_ids, chunks, answer)

    return {
        "answer": answer,
        "receipts": receipts,
        "chunks_retrieved": match_count,
        "chunks_cited": len(cited_ids),
        "ticker": ticker_upper or "",
        "question": question,
        "from_cache": False,
    }
