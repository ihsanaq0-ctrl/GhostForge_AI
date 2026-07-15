"""Email SMTP notification tool.

Sends emails via SMTP (free — uses any SMTP server).
Uses Python stdlib smtplib — no extra dependencies.

Actions:
- send_email: Send an email via SMTP
- health_check: Verify SMTP server connectivity
"""

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from app.tools.notifications.base import BaseNotificationTool, NotificationMessage


class EmailNotifier(BaseNotificationTool):
    """Send notifications via SMTP email (free)."""

    TOOL_TYPE = ToolType.REPORTING
    SUPPORTED_ACTIONS = ["send_email", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(
        self,
        host: str = "",
        port: int = 587,
        user: str = "",
        password: str = "",
        from_addr: str = "ghostforge@localhost",
        use_tls: bool = True,
    ) -> None:
        """Initialize email notifier.

        Args:
            host: SMTP server hostname
            port: SMTP server port (default 587 for TLS)
            user: SMTP username
            password: SMTP password
            from_addr: From email address
            use_tls: Use STARTTLS (default True)
        """
        metadata = ToolMetadata(
            name="email",
            description="Email notifications via SMTP (free)",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.USERNAME_PASSWORD,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["notification", "email", "smtp", "free"],
            config={"host": host, "port": port, "from": from_addr},
        )
        super().__init__(metadata)
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._from_addr = from_addr
        self._use_tls = use_tls
        self._config_ok = bool(host)
        self._config_message = "Email not configured — set SMTP_HOST (and SMTP_USER/SMTP_PASSWORD if needed)"

    async def initialize(self) -> None:
        """Log configuration on startup."""
        if self._config_ok:
            self._logger.info(
                "Email notifier configured",
                extra={"host": self._host, "port": self._port, "from": self._from_addr},
            )

    async def _send_impl(self, message: NotificationMessage) -> Dict[str, Any]:
        """Send an email via SMTP.

        Args:
            message: Notification to deliver

        Returns:
            Dict with delivery confirmation

        Raises:
            smtplib.SMTPException: If delivery fails
        """
        msg = MIMEMultipart("alternative")
        msg["From"] = self._from_addr
        msg["To"] = message.to
        msg["Subject"] = f"[GhostForge] {message.subject}" if message.subject else "[GhostForge] Notification"

        # HTML body with severity coloring
        severity_colors = {
            "critical": "#dc3545",
            "high": "#fd7e14",
            "medium": "#ffc107",
            "low": "#28a745",
            "info": "#17a2b8",
        }
        color = severity_colors.get(message.severity, "#17a2b8")

        html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px;">
  <div style="max-width: 600px; margin: 0 auto; border: 1px solid #e1e5e9; border-radius: 8px; overflow: hidden;">
    <div style="background-color: {color}; padding: 12px 20px;">
      <h2 style="color: white; margin: 0; font-size: 16px;">{message.subject or 'GhostForge AI Notification'}</h2>
    </div>
    <div style="padding: 20px; color: #24292e;">
      <p style="white-space: pre-wrap; margin: 0;">{message.body}</p>
    </div>
    <div style="padding: 12px 20px; background: #f6f8fa; font-size: 12px; color: #586069; border-top: 1px solid #e1e5e9;">
      <p style="margin: 0;">Severity: <strong>{message.severity}</strong> | GhostForge AI Platform</p>
    </div>
  </div>
</body>
</html>"""

        msg.attach(MIMEText(message.body, "plain"))
        msg.attach(MIMEText(html, "html"))

        # Send via SMTP (blocking operation in thread pool)
        loop = logging.getLogger().handlers[0].getChild("email").debug  # avoid blocking
        # Use asyncio.to_thread to avoid blocking the event loop
        import asyncio

        def _send():
            with smtplib.SMTP(self._host, self._port, timeout=15) as server:
                if self._use_tls:
                    server.starttls()
                if self._user:
                    server.login(self._user, self._password)
                server.send_message(msg)

        await asyncio.to_thread(_send)

        return {
            "success": True,
            "from": self._from_addr,
            "to": message.to,
            "subject": message.subject,
        }

    async def _health_check_impl(self) -> Dict[str, Any]:
        """Verify SMTP server is reachable by connecting and issuing HELO.

        Returns:
            Dict with status details
        """
        import asyncio

        def _check():
            with smtplib.SMTP(self._host, self._port, timeout=10) as server:
                server.ehlo("ghostforge")
                if self._use_tls:
                    server.starttls()
                    server.ehlo("ghostforge")
                return server

        await asyncio.to_thread(_check)

        return {
            "status": "healthy",
            "message": f"SMTP server reachable at {self._host}:{self._port}",
        }
