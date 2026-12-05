"""Configuration management using Pydantic Settings."""

import logging
import secrets
from typing import List, Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    # Application
    APP_NAME: str = "GhostForge AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = Field(default="local", description="Environment: local, lab, staging, production")
    DEBUG: bool = Field(default=False, description="Enable debug mode")

    # Database
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://user:password@localhost:5432/ghostforge",
        description="PostgreSQL database URL",
    )
    DB_POOL_SIZE: int = Field(default=20, description="Database connection pool size")
    DB_MAX_OVERFLOW: int = Field(default=10, description="Database max overflow connections")
    DB_POOL_RECYCLE: int = Field(default=3600, description="Database pool recycle time (seconds)")

    # Redis
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL",
    )
    REDIS_TIMEOUT: int = Field(default=5, description="Redis connection timeout (seconds)")

    # Qdrant (Vector DB)
    QDRANT_URL: str = Field(
        default="http://localhost:6333",
        description="Qdrant vector database URL",
    )
    QDRANT_TIMEOUT: int = Field(default=5, description="Qdrant connection timeout (seconds)")

    # API
    API_V1_STR: str = "/api/v1"
    MAX_REQUEST_BODY_SIZE: int = Field(
        default=10 * 1024 * 1024,  # 10 MB
        description="Maximum request body size in bytes",
    )
    CORS_ORIGINS: List[str] = Field(
        default=[
            "http://localhost",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001"
        ],
        description="Allowed CORS origins",
    )
    ALLOWED_HOSTS: List[str] = Field(
        default=["localhost", "127.0.0.1", "backend", "test", "testserver", ".ghostforge.local"],
        description="Allowed Host header values for TrustedHostMiddleware",
    )

    # Security
    SECRET_KEY: str = Field(
        default="",
        description="Secret key for JWT encoding (REQUIRED in staging/production). Must be at least 32 characters.",
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30, description="Access token expiration time"
    )
    ALGORITHM: str = Field(default="HS256", description="JWT algorithm")

    # External Integrations (free/self-hosted)
    WAZUH_BASE_URL: str = Field(default="", description="Wazuh Manager API base URL")
    WAZUH_API_TOKEN: str = Field(default="", description="Wazuh API JWT token")
    VELOCIRAPTOR_BASE_URL: str = Field(default="", description="Velociraptor API URL")
    VELOCIRAPTOR_API_KEY: str = Field(default="", description="Velociraptor API key")
    MISP_BASE_URL: str = Field(default="", description="MISP instance base URL")
    MISP_API_KEY: str = Field(default="", description="MISP API key")
    ABUSEIPDB_API_KEY: str = Field(default="", description="AbuseIPDB API key (free tier)")
    OTX_API_KEY: str = Field(default="", description="AlienVault OTX API key (free tier)")
    METASPLOIT_HOST: str = Field(default="127.0.0.1", description="Metasploit msfrpc host")
    METASPLOIT_PORT: int = Field(default=55553, description="Metasploit msfrpc port")
    METASPLOIT_PASSWORD: str = Field(default="", description="Metasploit msfrpc password")
    SLIVER_HOST: str = Field(default="127.0.0.1", description="Sliver C2 server host")
    SLIVER_PORT: int = Field(default=31337, description="Sliver C2 server port")
    GOPHISH_HOST: str = Field(default="127.0.0.1", description="Gophish server host")
    GOPHISH_PORT: int = Field(default=3333, description="Gophish API port")
    GOPHISH_API_KEY: str = Field(default="", description="Gophish API key")

    # Notification settings (free)
    SLACK_WEBHOOK_URL: str = Field(default="", description="Slack Incoming Webhook URL")
    SMTP_HOST: str = Field(default="", description="SMTP server hostname")
    SMTP_PORT: int = Field(default=587, description="SMTP server port")
    SMTP_USER: str = Field(default="", description="SMTP username")
    SMTP_PASSWORD: str = Field(default="", description="SMTP password")
    SMTP_FROM: str = Field(default="ghostforge@localhost", description="From email address")

    # Browser automation (Playwright — free, MIT license)
    BROWSER_HEADLESS: bool = Field(default=True, description="Run browser in headless mode")
    BROWSER_TIMEOUT: int = Field(default=30000, description="Browser action timeout (ms)")
    BROWSER_VIEWPORT_WIDTH: int = Field(default=1280, description="Browser viewport width")
    BROWSER_VIEWPORT_HEIGHT: int = Field(default=720, description="Browser viewport height")

    # LLM / AI Model provider
    MODEL_PROVIDER: str = Field(
        default="local", description="Model provider: 'local' (Ollama) or 'mock'"
    )
    OLLAMA_BASE_URL: str = Field(
        default="http://localhost:11434", description="Ollama server base URL"
    )
    OLLAMA_MODEL: str = Field(
        default="llama3.2:latest", description="Ollama model used for chat and intent classification"
    )
    OLLAMA_ALLOW_AUTO_INSTALL: bool = Field(
        default=False, description="Must explicitly opt-in for auto-install. Recommended: False in all environments, manually install models."
    )

    # Backend selection
    MEMORY_BACKEND: str = Field(
        default="inmemory",
        description="Memory backend: 'inmemory' or 'postgresql'",
    )
    EXPERIENCE_STORE_BACKEND: str = Field(
        default="inmemory",
        description="Experience store backend: 'inmemory' or 'postgresql'",
    )
    QDRANT_API_KEY: Optional[str] = Field(
        default=None,
        description="Optional API key for Qdrant Cloud / secured Qdrant instance",
    )
    QDRANT_ENABLED: bool = Field(
        default=True,
        description="Enable Qdrant vector storage for embeddings",
    )

    # Logging
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    LOG_DIR: str = Field(default="logs", description="Log file directory")

    # ── Operational security controls ──────────────────────────────────
    # These were previously declared only in docker-compose but never read
    # by Pydantic.  Now they are real validated settings.
    TOOL_EXECUTION_MODE: str = Field(
        default="disabled",
        description=(
            "How local tools execute: 'disabled' (no tool execution), "
            "'docker' (containerized executor — Phase 4), "
            "'local' (direct subprocess — NEVER in production)."
        ),
    )
    HIGH_RISK_ACTIONS_REQUIRE_APPROVAL: bool = Field(
        default=True,
        description="Require human approval for high-risk actions (campaigns, C2, payloads).",
    )
    DEFAULT_TOOL_NETWORK_POLICY: str = Field(
        default="deny_external",
        description="Default egress policy for tool containers: 'deny_external' or 'allow_approved'.",
    )
    UNSAFE_FEATURES_ENABLED: bool = Field(
        default=False,
        description=(
            "Master gate for red-team, C2, payload, and local-tool endpoints. "
            "Must remain False until Phase 2 security controls are implemented."
        ),
    )

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

    @model_validator(mode="after")
    def _validate_secret_key(self) -> "Settings":
        """Refuse to start with a weak or default SECRET_KEY in staging/production."""
        known_bad = {"", "change-me-in-production", "your-secret-key-change-in-production",
                     "your-super-secret-key-change-this-in-production-12345",
                     "changeme", "secret", "default", "password", "change_me"}

        is_dev = self.ENVIRONMENT in ("local", "development", "test")
        secret = self.SECRET_KEY

        if secret.lower() in known_bad or len(secret) < 32:
            msg = (
                f"SECRET_KEY is {'empty' if not secret else 'too short (' + str(len(secret)) + ' chars, need >= 32)'} "
                f"or set to a known-default value. "
                f"Set a strong SECRET_KEY in your .env file or environment (min 32 chars, use a random generator)."
            )
            if is_dev:
                logger.warning("⚠️  " + msg)
                logger.warning("⚠️  Generated random SECRET_KEY for local dev only. DO NOT deploy with this key.")
                self.SECRET_KEY = secrets.token_urlsafe(32)
            else:
                raise ValueError(
                    f"FATAL: SECRET_KEY is not securely configured.\n{msg}\n"
                    f"Refusing to start in '{self.ENVIRONMENT}' environment."
                )

        return self

    @model_validator(mode="after")
    def _validate_production_config(self) -> "Settings":
        """Fail-closed: refuse to start in production/staging with insecure settings."""
        is_prod = self.ENVIRONMENT in ("production", "staging")
        if not is_prod:
            return self

        errors: list[str] = []

        # Wildcard CORS is never acceptable in production
        if "*" in self.CORS_ORIGINS:
            errors.append(
                "CORS_ORIGINS contains '*'. Production requires explicit origin allowlist."
            )

        # Local subprocess execution is never acceptable in production
        if self.TOOL_EXECUTION_MODE == "local":
            errors.append(
                "TOOL_EXECUTION_MODE='local' is forbidden in production. "
                "Use 'disabled' or 'docker'."
            )

        # Unsafe features gate must remain off until Phase 2 controls exist
        if self.UNSAFE_FEATURES_ENABLED:
            errors.append(
                "UNSAFE_FEATURES_ENABLED=True is forbidden in production until "
                "Phase 2 (RoE, approvals, durable state) is complete."
            )

        # Approval must be required in production
        if not self.HIGH_RISK_ACTIONS_REQUIRE_APPROVAL:
            errors.append(
                "HIGH_RISK_ACTIONS_REQUIRE_APPROVAL must be True in production."
            )

        if errors:
            detail = "\n  - ".join(errors)
            raise ValueError(
                f"FATAL: Insecure configuration in '{self.ENVIRONMENT}' environment:\n"
                f"  - {detail}\n"
                f"Fix these settings before starting."
            )

        return self


# Create settings instance
settings = Settings()
