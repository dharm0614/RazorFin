"""Side-by-side company comparison context for AI chat."""

from __future__ import annotations

import json
from typing import Any


def build_comparison_context(context_data: dict[str, Any] | None) -> tuple[str, list[str]]:
    """Returns (prompt block, ticker list) for a multi-company comparison."""
    data = context_data or {}
    tickers_raw = data.get("tickers") or data.get("compare_tickers") or []
    tickers = [str(t).strip().upper() for t in tickers_raw if t]
    comparison = data.get("comparison") or {}

    if not tickers:
        return (
            "COMPANIES BEING COMPARED: none specified.\n",
            [],
        )

    block = (
        f"COMPANIES BEING COMPARED: {' vs '.join(tickers)}\n\n"
        "The subscriber is comparing these specific companies side by side. "
        "Answer questions about BOTH (or all) companies. Always reference specific "
        "data for each company. Never analyze just one company when two or more "
        "are being compared.\n\n"
        "COMPARISON DATA:\n"
        f"{json.dumps(comparison, indent=2, default=str)}\n"
    )
    return block, tickers
