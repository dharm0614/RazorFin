"""Materiality scoring for forensic filing deltas."""

from __future__ import annotations

import logging
import re
from typing import Any, Final

logger = logging.getLogger(__name__)

HIGH_PATTERNS: Final[list[re.Pattern[str]]] = [
    re.compile(p, re.I)
    for p in [
        r"going\s+concern",
        r"substantial\s+doubt.*ability\s+to\s+continue",
        r"new\s+legal\s+proceed",
        r"legal\s+proceeding.*(?:filed|commenced|initiated|received)",
        r"revenue\s+recognition\s+polic",
        r"material\s+weakness",
        r"executive\s+(?:departure|resign|terminated|appointed|named\s+as)",
        r"(?:ceo|cfo|chief\s+\w+\s+officer).*(?:resign|depart|appoint)",
        r"impairment\s+of\s+(?:goodwill|assets|intangible)",
        r"asset\s+impairment",
        r"debt\s+covenant\s+violation",
        r"covenant\s+(?:breach|default|violation)",
        r"sec\s+investigation",
        r"regulatory\s+(?:action|investigation|inquiry|subpoena)",
        r"receiver\s+appointed",
    ]
]

MEDIUM_PATTERNS: Final[list[re.Pattern[str]]] = [
    re.compile(p, re.I)
    for p in [
        r"new\s+risk\s+factor",
        r"risk\s+factor.*(?:increased|expanded|additional)",
        r"inventory.*(?:grow|increas).*(?:faster|outpac).*(?:revenue|sales)",
        r"accounts\s+receivable.*(?:grow|increas).*(?:faster|outpac).*(?:revenue|sales)",
        r"(?:cautious|uncertain|challenging|headwind).*(?:outlook|guidance|demand)",
        r"capital\s+allocation",
        r"share\s+repurchase\s+program",
        r"dividend\s+(?:suspended|reduced|eliminated)",
    ]
]

LOW_PATTERNS: Final[list[re.Pattern[str]]] = [
    re.compile(p, re.I)
    for p in [
        r"minor\s+(?:wording|clarif)",
        r"formatting",
        r"boilerplate",
        r"typographical",
        r"presented\s+for\s+completeness",
    ]
]


def _text_blob(change: dict[str, Any]) -> str:
    parts = [
        change.get("section_name", ""),
        change.get("change_type", ""),
        change.get("old_text", ""),
        change.get("new_text", ""),
        change.get("explanation", ""),
    ]
    return " ".join(str(p) for p in parts)


def score_materiality(change: dict[str, Any]) -> tuple[str, float]:
    """
    Classify a delta change as high, medium, or low materiality with confidence 0–1.
    """
    blob = _text_blob(change)
    change_type = (change.get("change_type") or "").lower()

    high_hits = sum(1 for pat in HIGH_PATTERNS if pat.search(blob))
    medium_hits = sum(1 for pat in MEDIUM_PATTERNS if pat.search(blob))
    low_hits = sum(1 for pat in LOW_PATTERNS if pat.search(blob))

    if change_type == "added" and "risk" in blob.lower():
        high_hits += 0
        medium_hits = max(medium_hits, 1)

    if change_type in ("added", "removed") and any(
        kw in blob.lower()
        for kw in ("legal proceeding", "going concern", "material weakness", "impairment")
    ):
        high_hits = max(high_hits, 1)

    if high_hits > 0:
        confidence = min(0.95, 0.65 + 0.1 * high_hits)
        return "high", confidence

    if medium_hits > 0:
        confidence = min(0.9, 0.55 + 0.1 * medium_hits)
        return "medium", confidence

    if low_hits > 0 and high_hits == 0 and medium_hits == 0:
        return "low", min(0.85, 0.5 + 0.1 * low_hits)

    if change_type in ("added", "removed"):
        return "medium", 0.55

    return "low", 0.5


def filter_material_changes(
    changes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return only high and medium materiality changes; log low materiality."""
    material: list[dict[str, Any]] = []
    for change in changes:
        level, confidence = score_materiality(change)
        change["materiality"] = level
        change["materiality_confidence"] = confidence
        if level in ("high", "medium"):
            material.append(change)
        else:
            logger.info(
                "Low materiality change (not alerting): section=%s type=%s — %s",
                change.get("section_name"),
                change.get("change_type"),
                (change.get("explanation") or "")[:120],
            )
    return material
