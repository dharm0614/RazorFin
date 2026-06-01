"""Word-level filing text diff for alert detail views."""

from __future__ import annotations

import difflib
import re
from typing import Literal

DiffOp = Literal["equal", "insert", "delete"]


def _tokenize(text: str) -> list[str]:
    if not text:
        return []
    return re.findall(r"\S+|\s+", text)


def word_level_diff(old_text: str, new_text: str) -> list[dict[str, str]]:
    """Return word-level diff operations for rendering inline highlights."""
    old_tokens = _tokenize(old_text or "")
    new_tokens = _tokenize(new_text or "")
    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens)
    ops: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            text = "".join(old_tokens[i1:i2])
            if text:
                ops.append({"type": "equal", "text": text})
        elif tag == "delete":
            text = "".join(old_tokens[i1:i2])
            if text:
                ops.append({"type": "delete", "text": text})
        elif tag == "insert":
            text = "".join(new_tokens[j1:j2])
            if text:
                ops.append({"type": "insert", "text": text})
        elif tag == "replace":
            old_part = "".join(old_tokens[i1:i2])
            new_part = "".join(new_tokens[j1:j2])
            if old_part:
                ops.append({"type": "delete", "text": old_part})
            if new_part:
                ops.append({"type": "insert", "text": new_part})
    return ops
