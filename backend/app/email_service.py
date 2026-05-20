"""Send transactional email (verification). Logs link when SMTP is not configured."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from config import settings


def verification_link(token: str, *, base_url: str) -> str:
    base = base_url.rstrip("/")
    return f"{base}/auth/verify-email?token={token}"


def send_verification_email(
    *,
    to_email: str,
    first_name: str,
    token: str,
    public_base_url: str,
) -> None:
    link = verification_link(token, base_url=public_base_url)
    subject = "Verify your RazorFin email"
    body = (
        f"Hi {first_name},\n\n"
        "Thanks for signing up for RazorFin. Please verify your email address "
        "by opening the link below:\n\n"
        f"{link}\n\n"
        "If you did not create an account, you can ignore this message.\n"
    )

    if not settings.smtp_host:
        print(
            f"[RazorFin] Email verification for {to_email} (SMTP not configured):\n  {link}"
        )
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from or settings.smtp_user or "noreply@razorfin.com"
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
        server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)

    print(f"[RazorFin] Verification email sent to {to_email}")
