"""App Store review account and test-account email verification bypass."""

from __future__ import annotations

APPLE_REVIEWER_EMAIL = "apple-review@razorfin.com"

BYPASS_VERIFICATION_EMAILS: frozenset[str] = frozenset(
    {
        APPLE_REVIEWER_EMAIL,
        "REMOVED_EMAIL",  # founder test account
    }
)

APP_DEEP_LINK_EMAIL_VERIFIED = "razorfin://email-verified"


def _normalized_email(email: str | None) -> str:
    return (email or "").strip().lower()


def is_bypass_verification_email(email: str | None) -> bool:
    return _normalized_email(email) in BYPASS_VERIFICATION_EMAILS


def is_apple_reviewer_email(email: str | None) -> bool:
    return _normalized_email(email) == APPLE_REVIEWER_EMAIL


def is_apple_reviewer_user(user: object) -> bool:
    email = getattr(user, "email", None)
    return is_apple_reviewer_email(email)
