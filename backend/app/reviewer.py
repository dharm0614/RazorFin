"""App Store review, founder test accounts, and bypass helpers."""

from __future__ import annotations

APPLE_REVIEWER_EMAIL = "apple-review@razorfin.app"


def _extra_reviewer_emails() -> frozenset[str]:
    """Emails from REVIEWER_EMAILS. Read at call time so .env is loaded first."""
    from config import get_settings

    raw = get_settings().reviewer_emails or ""
    return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())


def _bypass_emails() -> frozenset[str]:
    return frozenset({_normalized_email(APPLE_REVIEWER_EMAIL)}) | _extra_reviewer_emails()


APP_DEEP_LINK_EMAIL_VERIFIED = "razorfin://email-verified"
APP_DEEP_LINK_RESET_PASSWORD = "razorfin://reset-password"
APP_DEEP_LINK_LOGIN = "razorfin://login"


def _normalized_email(email: str | None) -> str:
    return (email or "").strip().lower()


def is_bypass_account(email: str | None) -> bool:
    """Verified Platinum with no paywall — apple-review and founder test emails."""
    return _normalized_email(email) in _bypass_emails()


def is_bypass_verification_email(email: str | None) -> bool:
    return is_bypass_account(email)


def is_bypass_user(user: object) -> bool:
    return is_bypass_account(getattr(user, "email", None))


def is_apple_reviewer_email(email: str | None) -> bool:
    return _normalized_email(email) == APPLE_REVIEWER_EMAIL


def is_apple_reviewer_user(user: object) -> bool:
    return is_apple_reviewer_email(getattr(user, "email", None))
