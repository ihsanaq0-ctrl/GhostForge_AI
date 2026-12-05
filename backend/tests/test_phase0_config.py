"""Tests for production configuration fail-closed behavior.

Verifies that Settings rejects insecure configuration in production/staging
and accepts it in local/test.
"""

import os
from unittest.mock import patch

import pytest


def _make_env(**overrides):
    """Build a minimal environment dict for Settings construction."""
    base = {
        "ENVIRONMENT": "local",
        "SECRET_KEY": "a" * 48,  # strong enough
        "DATABASE_URL": "postgresql+asyncpg://u:p@localhost:5432/db",
    }
    base.update(overrides)
    return base


class TestProductionConfigFailClosed:
    """Settings must refuse to start in production/staging with insecure config."""

    def test_production_rejects_wildcard_cors(self):
        """Wildcard CORS is forbidden in production."""
        env = _make_env(ENVIRONMENT="production", CORS_ORIGINS='["*"]')
        with patch.dict(os.environ, env, clear=False):
            from importlib import reload

            from pydantic import ValidationError

            import app.core.config as cfg
            with pytest.raises(ValidationError, match="CORS_ORIGINS"):
                reload(cfg)

    def test_production_rejects_local_tool_execution(self):
        """TOOL_EXECUTION_MODE='local' is forbidden in production."""
        env = _make_env(ENVIRONMENT="production", TOOL_EXECUTION_MODE="local")
        with patch.dict(os.environ, env, clear=False):
            from importlib import reload

            from pydantic import ValidationError

            import app.core.config as cfg
            with pytest.raises(ValidationError, match="TOOL_EXECUTION_MODE"):
                reload(cfg)

    def test_production_rejects_unsafe_features(self):
        """UNSAFE_FEATURES_ENABLED=True is forbidden in production."""
        env = _make_env(ENVIRONMENT="production", UNSAFE_FEATURES_ENABLED="true")
        with patch.dict(os.environ, env, clear=False):
            from importlib import reload

            from pydantic import ValidationError

            import app.core.config as cfg
            with pytest.raises(ValidationError, match="UNSAFE_FEATURES_ENABLED"):
                reload(cfg)

    def test_production_rejects_disabled_approvals(self):
        """HIGH_RISK_ACTIONS_REQUIRE_APPROVAL=False is forbidden in production."""
        env = _make_env(
            ENVIRONMENT="production",
            HIGH_RISK_ACTIONS_REQUIRE_APPROVAL="false",
        )
        with patch.dict(os.environ, env, clear=False):
            from importlib import reload

            from pydantic import ValidationError

            import app.core.config as cfg
            with pytest.raises(ValidationError, match="HIGH_RISK_ACTIONS_REQUIRE_APPROVAL"):
                reload(cfg)

    def test_local_allows_defaults(self):
        """Local environment starts with default safe values."""
        env = _make_env(ENVIRONMENT="local")
        with patch.dict(os.environ, env, clear=False):
            from importlib import reload

            import app.core.config as cfg
            reloaded = reload(cfg)
            assert reloaded.settings.ENVIRONMENT == "local"
            assert reloaded.settings.UNSAFE_FEATURES_ENABLED is False
            assert reloaded.settings.TOOL_EXECUTION_MODE == "disabled"

    def test_production_accepts_secure_config(self):
        """Production starts with all secure settings."""
        env = _make_env(
            ENVIRONMENT="production",
            UNSAFE_FEATURES_ENABLED="false",
            TOOL_EXECUTION_MODE="disabled",
            HIGH_RISK_ACTIONS_REQUIRE_APPROVAL="true",
        )
        with patch.dict(os.environ, env, clear=False):
            from importlib import reload

            import app.core.config as cfg
            reloaded = reload(cfg)
            assert reloaded.settings.ENVIRONMENT == "production"


class TestRedTeamEndpointGate:
    """Red-team endpoints return 501 when UNSAFE_FEATURES_ENABLED is False."""

    def test_require_unsafe_features_raises_501(self):
        """Feature gate raises HTTPException 501."""
        from fastapi import HTTPException

        from app.api.v1.endpoints.red_team import require_unsafe_features_enabled

        # Default is False — should raise
        with pytest.raises(HTTPException) as exc_info:
            require_unsafe_features_enabled()
        assert exc_info.value.status_code == 501
        assert "unavailable" in str(exc_info.value.detail)
