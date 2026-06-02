"""Context-aware chat: inject screen data + Pinecone retrieval."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator, Optional, Sequence
from uuid import UUID

from backend.app.models import Chunk
from backend.app.rag.citation_prompt import CITATION_INSTRUCTIONS
from backend.app.rag.pipeline import (
    _EMPTY_ANSWER,
    _build_user_message,
    _call_claude,
    _parse_cited_chunk_ids,
    embed_question,
    retrieve_relevant_chunks,
    stream_claude,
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

_CITE_INLINE_PATTERN = re.compile(
    r"\[\[CITE:([0-9a-fA-F\-]{36}):([^\]]+)\]\]"
    r"|\[CITE:([0-9a-fA-F\-]{36})\]"
    r"|CITE:([0-9a-fA-F\-]{36})",
)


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

    if t:
        return f"{company} {t} {expanded}"

    return expanded


def _section_slug(section_name: Optional[str]) -> str:
    if not section_name:
        return "general"
    return re.sub(r"[^a-z0-9]+", "_", section_name.lower()).strip("_") or "general"


def _chunk_passage_line(chunk: Chunk) -> str:
    section_slug = _section_slug(chunk.section_name)
    if chunk.filing_id:
        fid = str(chunk.filing_id)
        return (
            f"PASSAGE | filing_id={fid} | section={section_slug} | "
            f"label={chunk.section_name or section_slug}\n"
            f"Cite as: [[CITE:{fid}:{section_slug}]]\n"
            f"{chunk.raw_text or ''}"
        )
    if chunk.transcript_id:
        tid = str(chunk.transcript_id)
        return (
            f"PASSAGE | transcript_id={tid} | section={section_slug} | "
            f"label={chunk.section_name or section_slug}\n"
            f"Cite as: [[CITE:{tid}:{section_slug}]]\n"
            f"{chunk.raw_text or ''}"
        )
    cid = str(chunk.id)
    return (
        f"PASSAGE | chunk_id={cid} | section={section_slug}\n"
        f"Cite as: [[CITE:{cid}:{section_slug}]]\n"
        f"{chunk.raw_text or ''}"
    )


def _chunks_to_passages_text(chunks: list[Chunk]) -> str:
    if not chunks:
        return "(No additional filing passages retrieved.)"
    return "\n\n---\n\n".join(_chunk_passage_line(c) for c in chunks)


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

    from backend.app.rag.system_prompt import SYSTEM_PROMPT as _SYSTEM_PROMPT

    if context_type == "pre_earnings_brief":
        return f"""{SYSTEM_PROMPT}

The subscriber is currently viewing the Pre-Earnings Brief for {t}. Here is the complete brief that was generated from their SEC filings and earnings transcripts:

{ctx_json}

Use this brief as your primary context when answering questions. You can also reference the additional filing passages provided below.

When the subscriber asks about the pre brief, summarize what is in it. When they ask specific questions, answer from the brief content and the filing passages. Be specific and helpful. Never say you cannot find information about the pre brief — you have it right here.

Additional filing context from SEC filings:
{chunks_text}"""

    if context_type == "company_profile":
        return f"""{_SYSTEM_PROMPT}

The subscriber is viewing the company profile for {t}. Here is the profile data including recent filing activity, alerts, insider summary, and health context:

{ctx_json}

Use this profile as primary context. Answer questions about the company, its filings, alerts, insider activity, and health signals using this data and the filing passages below.

Additional filing context from SEC filings:
{chunks_text}"""

    if context_type == "alert_detail":
        return f"""{_SYSTEM_PROMPT}

The subscriber is viewing an alert for {t}. Here is the alert content including what changed:

{ctx_json}

Explain the alert, what changed, and why it matters using this alert data and the supporting filing passages below.

Additional filing context from SEC filings:
{chunks_text}"""

    ticker_line = f"The subscriber is asking about {t}." if t else ""
    return f"""{_SYSTEM_PROMPT}

{ticker_line}

Filing passages:
{chunks_text}"""


async def prepare_chat(
    question: str,
    ticker: Optional[str] = None,
    context_type: Optional[str] = None,
    context_data: Optional[dict[str, Any]] = None,
    conversation_history: Optional[Sequence[dict[str, str]]] = None,
    filing_type: Optional[str] = None,
    filing_id: Optional[str] = None,
    source_types: Optional[Sequence[str]] = None,
) -> PreparedChat:
    """Build prompts and retrieval context for chat (streaming or batch)."""
    from backend.app.rag.pipeline import SYSTEM_PROMPT

    screen_context_types = {"pre_earnings_brief", "company_profile", "alert_detail"}
    has_screen_context = bool(
        context_data and context_type in screen_context_types
    )

    ticker_upper = (ticker or "").upper() if ticker else ""

    if not has_screen_context:
        if not ticker_upper:
            return PreparedChat(
                system_prompt="",
                user_message="",
                chunks=[],
                chunks_retrieved=0,
                ticker="",
                instant_answer=(
                    "Please select a company to ask about, or open a company screen first."
                ),
            )
        # General RAG path — use standard pipeline messages
        search_query = build_search_query(question, "general", None, ticker_upper)
        question_vector = await embed_question(search_query)
        chunks, match_count = await retrieve_relevant_chunks(
            question_vector,
            ticker_upper,
            filing_type=filing_type,
            filing_id=filing_id,
            source_types=source_types,
        )
        passages = _chunks_to_passages_text(chunks)
        system = f"{SYSTEM_PROMPT}\n\nSOURCE PASSAGES:\n{passages}"
        user_msg = (
            _build_user_message(question, chunks)
            if chunks
            else f"QUESTION: {question}\n\n(No specific filing passages were retrieved — use your financial knowledge plus any context above.)"
        )
        return PreparedChat(
            system_prompt=system,
            user_message=user_msg,
            chunks=chunks,
            chunks_retrieved=match_count,
            ticker=ticker_upper,
            conversation_history=conversation_history,
        )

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

    chunks_text = _chunks_to_passages_text(chunks)
    system_prompt = build_context_system_prompt(
        context_type, context_data, ticker_upper, chunks_text
    )
    user_message = (
        f"QUESTION: {question}\n\n"
        "Answer the subscriber's question using the system context above."
    )

    return PreparedChat(
        system_prompt=system_prompt,
        user_message=user_message,
        chunks=chunks,
        chunks_retrieved=match_count,
        ticker=ticker_upper,
        conversation_history=conversation_history,
    )


def parse_cited_ids_from_answer(answer: str) -> list[UUID]:
    """Extract chunk or filing UUIDs cited in the answer."""
    seen: set[str] = set()
    ids: list[UUID] = []
    for match in _CITE_INLINE_PATTERN.finditer(answer):
        for raw in (match.group(1), match.group(3), match.group(4)):
            if not raw or raw in seen:
                continue
            try:
                UUID(raw)
            except ValueError:
                continue
            seen.add(raw)
            ids.append(UUID(raw))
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
) -> dict[str, Any]:
    cited_ids = parse_cited_ids_from_answer(answer)
    receipts = await build_receipts(cited_ids, chunks, answer)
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
) -> dict[str, Any]:
    _ = user_id
    prepared = await prepare_chat(
        question=question,
        ticker=ticker,
        context_type=context_type,
        context_data=context_data,
        conversation_history=conversation_history,
        filing_type=filing_type,
        filing_id=filing_id,
        source_types=source_types,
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
    )
