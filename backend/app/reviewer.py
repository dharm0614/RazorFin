"""App Store review account helpers (apple-review@razorfin.com only)."""

from __future__ import annotations

APPLE_REVIEWER_EMAIL = "apple-review@razorfin.com"


def is_apple_reviewer_email(email: str | None) -> bool:
    return (email or "").strip().lower() == APPLE_REVIEWER_EMAIL


def is_apple_reviewer_user(user: object) -> bool:
    email = getattr(user, "email", None)
    return is_apple_reviewer_email(email)
