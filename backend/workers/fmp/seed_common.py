"""Shared helpers for FMP seed scripts (logging, companies, resume checkpoints)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from backend.app.database import AsyncSessionLocal
from backend.app.models import Company

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def setup_dual_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    for handler in (
        logging.FileHandler(log_path, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ):
        handler.setFormatter(fmt)
        root.addHandler(handler)


async def load_companies_by_universe_rank(universe: list[str]) -> list[Company]:
    """Companies in universe order (≈ market-cap rank)."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Company).where(Company.ticker.in_([t.upper() for t in universe]))
        )
        by_ticker = {c.ticker.upper(): c for c in result.scalars().all()}

    ordered: list[Company] = []
    for symbol in universe:
        company = by_ticker.get(symbol.upper())
        if company:
            ordered.append(company)
    return ordered


def slice_companies_window(
    companies: list[Company],
    *,
    offset: int = 0,
    limit: Optional[int] = None,
) -> list[Company]:
    if offset >= len(companies):
        return []
    end = offset + limit if limit is not None else None
    return companies[offset:end]


def load_resume_checkpoint(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_resume_checkpoint(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def log_company_progress(
    *,
    label: str,
    idx: int,
    total: int,
    universe_rank: int,
    ticker: str,
    extra: str = "",
) -> None:
    if idx % 10 != 0 and idx != total:
        return
    suffix = f" {extra}" if extra else ""
    msg = (
        f"[progress] {label} company {idx}/{total} "
        f"(universe #{universe_rank}) {ticker}{suffix}"
    )
    logger.info(msg)
    print(msg, flush=True)
