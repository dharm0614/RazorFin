"""App Store review, founder test accounts, and bypass helpers."""

from __future__ import annotations

APPLE_REVIEWER_EMAIL = "apple-review@razorfin.app"

BYPASS_EMAILS: frozenset[str] = frozenset(
    {
        APPLE_REVIEWER_EMAIL,
        "REMOVED_EMAIL",  # founder test account
    }
)

# Backwards-compatible alias used by email verification bypass.
BYPASS_VERIFICATION_EMAILS = BYPASS_EMAILS

APP_DEEP_LINK_EMAIL_VERIFIED = "razorfin://email-verified"
APP_DEEP_LINK_RESET_PASSWORD = "razorfin://reset-password"
APP_DEEP_LINK_LOGIN = "razorfin://login"


def _normalized_email(email: str | None) -> str:
    return (email or "").strip().lower()


def is_bypass_account(email: str | None) -> bool:
    """Verified Platinum with no paywall — apple-review and founder test emails."""
    return _normalized_email(email) in BYPASS_EMAILS


def is_bypass_verification_email(email: str | None) -> bool:
    return is_bypass_account(email)


def is_bypass_user(user: object) -> bool:
    return is_bypass_account(getattr(user, "email", None))


def is_apple_reviewer_email(email: str | None) -> bool:
    return _normalized_email(email) == APPLE_REVIEWER_EMAIL


def is_apple_reviewer_user(user: object) -> bool:
    return is_apple_reviewer_email(getattr(user, "email", None))
