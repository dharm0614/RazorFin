"""Transactional email via Resend (verification and welcome)."""

from __future__ import annotations

import html
import logging

import resend

from config import settings

logger = logging.getLogger(__name__)

_BRAND_GREEN = "#0A3D2A"
_PASSWORD_RESET_FROM = "RazorFin <support@razorfin.app>"
_APP_STORE_URL = "https://apps.apple.com/app/razorfin"
_GOOGLE_PLAY_URL = "https://play.google.com/store/apps/details?id=com.razorfin.app"
_API_BASE_URL = "https://razorfin-api-production.up.railway.app"


def verification_link(token: str, *, base_url: str = "") -> str:
    """Always use Railway API URL so verification works without custom DNS."""
    return f"{_API_BASE_URL}/auth/verify-email?token={token}"


def password_reset_link(token: str, *, base_url: str = "") -> str:
    """Always use Railway API URL so reset works without custom DNS."""
    return f"{_API_BASE_URL}/auth/reset-password?token={token}"


def _configure_resend() -> bool:
    if not settings.resend_api_key:
        return False
    resend.api_key = settings.resend_api_key
    return True


def _from_address() -> str:
    addr = (settings.resend_from_email or "support@razorfin.app").strip()
    return f"RazorFin <{addr}>"


def _send_html(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    from_address: str | None = None,
) -> bool:
    if not _configure_resend():
        logger.warning(
            "RESEND_API_KEY not configured; email to %s not sent (subject: %s)",
            to_email,
            subject,
        )
        return False

    try:
        resend.Emails.send(
            {
                "from": from_address or _from_address(),
                "to": [to_email],
                "subject": subject,
                "html": html_body,
            }
        )
        logger.info("Email sent to %s: %s", to_email, subject)
        return True
    except Exception as exc:
        logger.exception("Email send failed to %s: %s", to_email, exc)
        print(f"Email send failed: {exc}")
        return False


def _email_shell(*, body_html: str) -> str:
    return f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
        <h1 style="color: {_BRAND_GREEN}; font-size: 24px; margin-bottom: 8px;">RazorFin</h1>
        {body_html}
    </div>
    """


def send_verification_email(
    *,
    to_email: str,
    first_name: str,
    token: str,
    public_base_url: str,
) -> bool:
    """Send verification email after registration or resend."""
    verification_url = verification_link(token, base_url=public_base_url)
    safe_name = html.escape(first_name)
    safe_url = html.escape(verification_url)

    body = f"""
        <p style="color: #333; font-size: 16px;">Hi {safe_name},</p>
        <p style="color: #333; font-size: 16px;">Please verify your email address to complete your RazorFin registration.</p>
        <a href="{safe_url}" style="display: inline-block; background-color: {_BRAND_GREEN}; color: white; padding: 14px 28px; text-decoration: none; border-radius: 6px; font-size: 16px; font-weight: bold; margin: 20px 0;">Verify Email Address</a>
        <p style="color: #666; font-size: 14px; margin-top: 24px;">If the button doesn't work, copy and paste this link into your browser:</p>
        <p style="color: {_BRAND_GREEN}; font-size: 14px; word-break: break-all;">{safe_url}</p>
        <hr style="border: none; border-top: 1px solid #eee; margin: 32px 0;">
        <p style="color: #999; font-size: 12px;">If you did not create a RazorFin account you can safely ignore this email.</p>
    """

    sent = _send_html(
        to_email=to_email,
        subject="Verify your RazorFin account",
        html_body=_email_shell(body_html=body),
    )
    if not sent:
        print(
            f"[RazorFin] Verification link for {to_email} (Resend not configured):\n"
            f"  {verification_url}"
        )
    return sent


def verification_success_page(*, deep_link: str) -> str:
    """HTML shown in Safari after the user taps the verify link in email."""
    safe_link = html.escape(deep_link)
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Email verified — RazorFin</title>
    </head>
    <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px; text-align: center;">
        <h1 style="color: {_BRAND_GREEN}; font-size: 24px;">RazorFin</h1>
        <p style="color: #333; font-size: 18px; font-weight: 600;">Your email is verified.</p>
        <p style="color: #666; font-size: 16px;">You can return to the RazorFin app and sign in.</p>
        <a href="{safe_link}" style="display: inline-block; background-color: {_BRAND_GREEN}; color: white; padding: 14px 28px; text-decoration: none; border-radius: 6px; font-size: 16px; font-weight: bold; margin: 24px 0;">Open RazorFin</a>
        <p style="color: #999; font-size: 13px;">If the button does not open the app, switch back to RazorFin manually — your account is ready.</p>
    </body>
    </html>
    """


def verification_error_page(*, message: str) -> str:
    safe_message = html.escape(message)
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Verification failed — RazorFin</title>
    </head>
    <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px; text-align: center;">
        <h1 style="color: {_BRAND_GREEN}; font-size: 24px;">RazorFin</h1>
        <p style="color: #c0392b; font-size: 16px;">{safe_message}</p>
        <p style="color: #666; font-size: 14px;">Open the app and tap &quot;Resend verification email&quot; to get a new link.</p>
    </body>
    </html>
    """


def send_password_reset_email(
    *,
    to_email: str,
    first_name: str,
    token: str,
    public_base_url: str,
) -> bool:
    """Send password reset link (expires in 1 hour)."""
    reset_url = password_reset_link(token, base_url=public_base_url)
    safe_name = html.escape(first_name)
    safe_url = html.escape(reset_url)

    html_body = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
            </head>
            <body style="margin:0;padding:0;background:#0A0A0F;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
                <table width="100%" cellpadding="0" cellspacing="0" style="background:#0A0A0F;padding:40px 20px;">
                    <tr>
                        <td align="center">
                            <table width="480" cellpadding="0" cellspacing="0" style="background:#141420;border-radius:16px;border:1px solid #1E1E2E;overflow:hidden;">
                                <tr>
                                    <td style="padding:32px;text-align:center;border-bottom:1px solid #1E1E2E;">
                                        <span style="font-size:24px;font-weight:800;color:#00D26A;">RazorFin</span>
                                    </td>
                                </tr>
                                <tr>
                                    <td style="padding:40px 32px;text-align:center;">
                                        <h1 style="color:#FFFFFF;font-size:22px;font-weight:700;margin:0 0 12px;">Reset your password</h1>
                                        <p style="color:#8B8FA8;font-size:15px;line-height:1.6;margin:0 0 32px;">
                                            Hi {safe_name}, we received a request to reset your RazorFin password.
                                            This link expires in 1 hour.
                                        </p>
                                        <a href="{safe_url}"
                                           style="display:inline-block;background:#00D26A;color:#000000;font-size:16px;font-weight:700;padding:16px 40px;border-radius:12px;text-decoration:none;">
                                            Reset Password
                                        </a>
                                        <p style="color:#4B5563;font-size:13px;margin:24px 0 0;">
                                            If you did not request this, ignore this email. Your password will not change.
                                        </p>
                                    </td>
                                </tr>
                                <tr>
                                    <td style="padding:20px 32px;text-align:center;border-top:1px solid #1E1E2E;">
                                        <p style="color:#4B5563;font-size:12px;margin:0;">
                                            RazorFin • support@razorfin.app
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </body>
            </html>
            """

    sent = _send_html(
        to_email=to_email,
        subject="Reset your RazorFin password",
        html_body=html_body,
        from_address=_PASSWORD_RESET_FROM,
    )
    if not sent:
        print(
            f"[RazorFin] Password reset link for {to_email} (Resend not configured):\n"
            f"  {reset_url}"
        )
    return sent


def password_reset_success_page(*, deep_link: str) -> str:
    safe_link = html.escape(deep_link)
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Reset password — RazorFin</title>
    </head>
    <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px; text-align: center;">
        <h1 style="color: {_BRAND_GREEN}; font-size: 24px;">RazorFin</h1>
        <p style="color: #333; font-size: 18px; font-weight: 600;">Set your new password</p>
        <p style="color: #666; font-size: 16px;">Open the RazorFin app to choose a new password.</p>
        <a href="{safe_link}" style="display: inline-block; background-color: {_BRAND_GREEN}; color: white; padding: 14px 28px; text-decoration: none; border-radius: 6px; font-size: 16px; font-weight: bold; margin: 24px 0;">Open RazorFin</a>
        <p style="color: #999; font-size: 13px;">If the button does not open the app, switch back to RazorFin manually.</p>
    </body>
    </html>
    """


def password_reset_error_page(*, message: str) -> str:
    safe_message = html.escape(message)
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Reset failed — RazorFin</title>
    </head>
    <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px; text-align: center;">
        <h1 style="color: {_BRAND_GREEN}; font-size: 24px;">RazorFin</h1>
        <p style="color: #c0392b; font-size: 16px;">{safe_message}</p>
        <p style="color: #666; font-size: 14px;">Request a new reset link from the login screen in the app.</p>
    </body>
    </html>
    """


def send_welcome_email(*, to_email: str, first_name: str) -> bool:
    """Send welcome email after successful email verification."""
    safe_name = html.escape(first_name)
    app_store = html.escape(_APP_STORE_URL)
    play_store = html.escape(_GOOGLE_PLAY_URL)

    body = f"""
        <p style="color: #333; font-size: 16px;">Hi {safe_name},</p>
        <p style="color: #333; font-size: 16px;">Your account is verified. Download the app and connect your portfolio to get started.</p>
        <p style="margin: 24px 0;">
            <a href="{app_store}" style="display: inline-block; background-color: {_BRAND_GREEN}; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-size: 15px; font-weight: bold; margin-right: 12px;">App Store</a>
            <a href="{play_store}" style="display: inline-block; background-color: #333; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-size: 15px; font-weight: bold;">Google Play</a>
        </p>
        <p style="color: #666; font-size: 14px;">Store links are placeholders until the apps are published.</p>
    """

    return _send_html(
        to_email=to_email,
        subject="Welcome to RazorFin",
        html_body=_email_shell(body_html=body),
    )
