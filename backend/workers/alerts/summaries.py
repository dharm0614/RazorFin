"""Claude-generated investor-facing alert summaries."""

from __future__ import annotations

import logging
import os

import anthropic

logger = logging.getLogger(__name__)

_SUMMARY_MODEL = "claude-haiku-4-5-20251001"
_EXPLANATION_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")


def _anthropic_client() -> anthropic.AsyncAnthropic | None:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        return None
    return anthropic.AsyncAnthropic(api_key=api_key)


def _text_from_response(response: anthropic.types.Message) -> str:
    parts: list[str] = []
    for block in response.content:
        if block.type == "text":
            parts.append(block.text)
    return "".join(parts).strip()


async def generate_alert_summary(
    ticker: str,
    change_description: str,
    filing_type: str,
) -> str:
    """One-sentence push notification summary (max ~120 characters)."""
    client = _anthropic_client()
    if client is None:
        return _fallback_summary(change_description)

    prompt = f"""You are analyzing a change detected in a {filing_type} SEC filing for {ticker}.

Change detected: {change_description}

Write ONE sentence (max 120 characters) explaining what changed and why an investor should care.
Be specific. Be direct. No fluff.

Examples of good summaries:
- "New risk factor added about regulatory scrutiny in EU markets affecting 23% of revenue"
- "Management guidance for Q3 revenue lowered by 8% versus prior quarter language"
- "Insider selling language added to risk factors for first time in 4 quarters"

Write only the summary sentence, nothing else."""

    try:
        response = await client.messages.create(
            model=_SUMMARY_MODEL,
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}],
        )
        text = _text_from_response(response)
        if text:
            return text[:200]
    except Exception as exc:
        logger.warning("generate_alert_summary failed for %s: %s", ticker, exc)

    return _fallback_summary(change_description)


async def generate_alert_explanation(
    *,
    ticker: str,
    filing_type: str,
    section_name: str,
    change_type: str,
    old_text: str,
    new_text: str,
    change_description: str,
) -> str:
    """One-paragraph detail-screen explanation grounded in the changed text."""
    client = _anthropic_client()
    if client is None:
        return change_description or "A material change was detected in this filing."

    prompt = f"""You are a forensic financial analyst explaining a change in a {filing_type} SEC filing for {ticker}.

Section: {section_name}
Change type: {change_type}
Detected change: {change_description}

Removed text:
{(old_text or "—")[:2000]}

Added text:
{(new_text or "—")[:2000]}

Write ONE paragraph (3-5 sentences) explaining what changed and why it matters to an investor.
Be specific, direct, and grounded in the changed text. No bullet points."""

    try:
        response = await client.messages.create(
            model=_EXPLANATION_MODEL,
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        text = _text_from_response(response)
        if text:
            return text
    except Exception as exc:
        logger.warning("generate_alert_explanation failed for %s: %s", ticker, exc)

    return change_description or "A material change was detected in this filing."


def _fallback_summary(change_description: str) -> str:
    if not change_description:
        return "Material filing change detected. Tap to see what changed."
    line = change_description.strip().split("\n")[0].strip()
    if len(line) > 120:
        return line[:117] + "..."
    return line
