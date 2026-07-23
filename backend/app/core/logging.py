"""Logging configuration for GhostForge AI backend."""

import json
import logging
import logging.config
import sys
from pathlib import Path
from typing import Any, Dict

from app.core.config import settings


# Standard logging format
STANDARD_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
DETAILED_FORMAT = (
    "%(asctime)s - %(name)s - [%(filename)s:%(lineno)d] - %(levelname)s - %(message)s"
)


class JSONFormatter(logging.Formatter):
    """Custom JSON formatter for structured logging.

    Includes correlation_id from the record's extra dict if available.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON."""
        log_data = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Include extra fields if present (e.g. correlation_id, task_id)
        for key in ("correlation_id", "task_id", "agent_id", "tool_name", "user_id"):
            if hasattr(record, key):
                log_data[key] = getattr(record, key)
            elif "extra" in record.__dict__ and isinstance(record.__dict__.get("extra"), dict):
                extra = record.__dict__["extra"]
                if key in extra:
                    log_data[key] = extra[key]

        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, default=str)


def get_logging_config() -> Dict[str, Any]:
    """Get logging configuration dictionary."""
    log_level = settings.LOG_LEVEL.upper()

    config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": STANDARD_FORMAT,
            },
            "detailed": {
                "format": DETAILED_FORMAT,
            },
            "json": {
                "()": JSONFormatter,
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": log_level,
                "formatter": "json" if not settings.DEBUG else "detailed",
                "stream": "ext://sys.stdout",
            },
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": log_level,
                "formatter": "json",
                "filename": "logs/ghostforge.log",
                "maxBytes": 10485760,  # 10MB
                "backupCount": 5,
            },
            "audit_file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": "INFO",
                "formatter": "json",
                "filename": "logs/audit.log",
                "maxBytes": 10485760,  # 10MB
                "backupCount": 10,
            },
        },
        "loggers": {
            "uvicorn": {
                "handlers": ["console"],
                "level": log_level,
                "propagate": False,
            },
            "uvicorn.access": {
                "handlers": ["console"],
                "level": log_level,
                "propagate": False,
            },
            "sqlalchemy": {
                "handlers": ["console"],
                "level": "WARNING",
                "propagate": False,
            },
            "app": {
                "handlers": ["console", "file"],
                "level": log_level,
                "propagate": False,
            },
            "audit": {
                "handlers": ["audit_file"],
                "level": "INFO",
                "propagate": False,
            },
        },
        "root": {
            "level": log_level,
            "handlers": ["console", "file"],
        },
    }

    return config


def configure_logging() -> None:
    """Configure logging for the application."""
    # Create logs directory if it doesn't exist
    log_dir = Path(settings.LOG_DIR)
    log_dir.mkdir(exist_ok=True)

    # Apply logging configuration
    config = get_logging_config()
    logging.config.dictConfig(config)


def get_logger(name: str) -> logging.Logger:
    """
    Get a configured logger instance.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


def get_audit_logger(name: str = "audit") -> logging.Logger:
    """
    Get the audit logger for compliance tracking.

    Args:
        name: Logger name (default: "audit")

    Returns:
        Audit logger instance
    """
    return logging.getLogger(name)
