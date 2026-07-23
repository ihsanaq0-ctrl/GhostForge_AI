"""Simple email sending utility for non-tool use (password reset, notifications).

Uses the SMTP settings from app.core.config. Falls back gracefully if
SMTP is not configured — returns False so callers can handle the fallback.
"""

import asyncio
import logging
import smtplib
from email.mime.text import MIMEText
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


async def send_email(
    to: str,
    subject: str,
    body: str,
    from_addr: Optional[str] = None,
) -> bool:
    """Send an email via the configured SMTP server.

    Returns True if the email was sent successfully, False otherwise.
    This is intentionally non-blocking — callers should not depend on
    email delivery for critical logic.
    """
    host = settings.SMTP_HOST
    if not host:
        logger.debug(f"SMTP not configured — would send email to {to}: {subject}")
        return False

    port = settings.SMTP_PORT or 587
    user = settings.SMTP_USER or ""
    password = settings.SMTP_PASSWORD or ""
    sender = from_addr or settings.SMTP_FROM or "ghostforge@localhost"

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to

    try:
        loop = asyncio.get_event_loop()

        def _send() -> None:
            with smtplib.SMTP(host, port, timeout=15) as server:
                if port == 587:
                    server.starttls()
                if user:
                    server.login(user, password)
                server.sendmail(sender, [to], msg.as_string())

        await loop.run_in_executor(None, _send)
        logger.info(f"Email sent to {to}: {subject}")
        return True
    except Exception as e:
        logger.warning(f"Failed to send email to {to}: {e}")
        return False
