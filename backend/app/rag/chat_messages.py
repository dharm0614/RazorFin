"""Build Claude user messages with supplementary RazorFin context."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from backend.app.models import Chunk

_CITE_HINT = (
    "When citing specific language from the excerpts below, you MUST use the exact "
    "citation token shown in each passage header: [[CITE:id:section_slug]]. "
    "Use the filing_id for SEC filings, transcript_id for earnings call / prepared remarks "
    "excerpts, or chunk_id when that is what the header provides. "
    "Place citations inline immediately after the claim they support."
)


def _section_slug(section_name: Optional[str]) -> str:
    if not section_name:
        return "general"
    return re.sub(r"[^a-z0-9]+", "_", section_name.lower()).strip("_") or "general"


def _chunk_passage_line(chunk: Chunk, score: float | None = None) -> str:
    section_slug = _section_slug(chunk.section_name)
    score_label = f" | relevance: {score:.2f}" if score is not None else ""
    header = chunk.section_name or section_slug
    if chunk.filing_id:
        fid = str(chunk.filing_id)
        return (
            f"[FILING | {header}{score_label}]\n"
            f"filing_id={fid} | section={section_slug}\n"
            f"Cite as: [[CITE:{fid}:{section_slug}]]\n"
            f"{chunk.raw_text or ''}"
        )
    if chunk.transcript_id:
        tid = str(chunk.transcript_id)
        return (
            f"[TRANSCRIPT | {header}{score_label}]\n"
            f"transcript_id={tid} | section={section_slug}\n"
            f"Cite as: [[CITE:{tid}:{section_slug}]]\n"
            f"{chunk.raw_text or ''}"
        )
    cid = str(chunk.id)
    return (
        f"[CHUNK | {header}{score_label}]\n"
        f"chunk_id={cid} | section={section_slug}\n"
        f"Cite as: [[CITE:{cid}:{section_slug}]]\n"
        f"{chunk.raw_text or ''}"
    )


def format_chunks_for_context(chunks: list[Chunk], limit: int = 12) -> str:
    if not chunks:
        return ""
    return "\n\n---\n\n".join(_chunk_passage_line(c) for c in chunks[:limit])


def build_current_user_message(
    question: str,
    ticker: Optional[str],
    context_type: Optional[str],
    context_data: Optional[dict[str, Any]],
    chunks: list[Chunk],
    company_context: Optional[str] = None,
    portfolio_context: Optional[str] = None,
) -> str:
    """Inject screen context and filing excerpts as supplementary — never as a gate."""
    parts: list[str] = []
    ticker_upper = (ticker or (context_data or {}).get("ticker") or "").upper()

    if portfolio_context and portfolio_context.strip():
        parts.append(portfolio_context.strip())

    if context_type == "pre_earnings_brief" and context_data:
        parts.append(
            f"RAZORFIN PRE-EARNINGS BRIEF FOR {ticker_upper or 'COMPANY'}:\n"
            f"{json.dumps(context_data, indent=2, default=str)}\n"
        )
    elif context_type == "company_profile" and context_data:
        parts.append(
            f"RAZORFIN COMPANY DATA FOR {ticker_upper or 'COMPANY'}:\n"
            f"{json.dumps(context_data, indent=2, default=str)}\n"
        )
    elif context_type == "alert_detail" and context_data:
        parts.append(
            "RAZORFIN ALERT DETAIL:\n"
            f"{json.dumps(context_data, indent=2, default=str)}\n"
        )
    if company_context and company_context.strip():
        parts.append(company_context.strip())

    if chunks:
        chunks_formatted = format_chunks_for_context(chunks)
        parts.append(
            "RECENT FILING EXCERPTS FROM RAZORFIN DATABASE "
            "(use these for specific recent details and to cite specific language):\n"
            f"{chunks_formatted}\n"
            f"{_CITE_HINT}\n"
        )
    else:
        if context_type == "portfolio":
            topic = "the subscriber's portfolio"
        elif context_type == "watchlist":
            topic = "the subscriber's research watchlist"
        elif context_type in ("comparison", "compare"):
            tickers = (context_data or {}).get("tickers") or (context_data or {}).get(
                "compare_tickers"
            ) or []
            topic = f"the comparison between {' and '.join(str(t).upper() for t in tickers)}"
        else:
            topic = ticker_upper or "this topic"
        parts.append(
            f"NOTE: No specific filing excerpts were retrieved for this query. "
            f"Answer from your comprehensive financial knowledge about {topic}. "
            f"If you reference specific recent figures, note when they are from your "
            f"training knowledge versus a retrieved filing.\n"
        )

    parts.append(f"SUBSCRIBER QUESTION: {question}")
    return "\n\n".join(parts)
