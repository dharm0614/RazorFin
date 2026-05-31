"""
Send a test verification email via Resend.

Usage (from project root):
  python -m backend.scripts.send_test_email --email you@example.com
  python -m backend.scripts.send_test_email --email you@example.com --welcome
"""

from __future__ import annotations

import argparse
import secrets

from backend.app.email_service import send_verification_email, send_welcome_email
from config import settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a test RazorFin email via Resend")
    parser.add_argument("--email", required=True, help="Recipient inbox to test")
    parser.add_argument("--first-name", default="Dharm", help="First name in email body")
    parser.add_argument(
        "--welcome",
        action="store_true",
        help="Send welcome email instead of verification",
    )
    args = parser.parse_args()

    if not settings.resend_api_key:
        raise SystemExit("RESEND_API_KEY is missing from .env")

    base = (settings.app_public_url or "http://localhost:8000").rstrip("/")

    if args.welcome:
        ok = send_welcome_email(to_email=args.email, first_name=args.first_name)
        kind = "welcome"
    else:
        token = secrets.token_urlsafe(32)
        ok = send_verification_email(
            to_email=args.email,
            first_name=args.first_name,
            token=token,
            public_base_url=base,
        )
        kind = "verification"

    if ok:
        print(f"Sent {kind} email to {args.email}")
    else:
        raise SystemExit(f"Failed to send {kind} email — check logs above")


if __name__ == "__main__":
    main()
