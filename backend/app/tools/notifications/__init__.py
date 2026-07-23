"""Notification adapters package — Slack webhook and Email SMTP."""

from app.tools.notifications.base import BaseNotificationTool, NotificationMessage
from app.tools.notifications.slack import SlackNotifier
from app.tools.notifications.email import EmailNotifier

__all__ = [
    "BaseNotificationTool",
    "NotificationMessage",
    "SlackNotifier",
    "EmailNotifier",
]
