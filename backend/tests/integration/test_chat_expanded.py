"""Expanded integration tests for Chat endpoints.

Covers: POST /api/v1/chat/message (REST), conversation store,
error handling, rate limiting, and edge cases.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import User
from app.core.security import jwt_manager


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ======================================================================
# REST Chat Message
# ======================================================================

@pytest.mark.asyncio
class TestChatMessage:
    """Tests for POST /api/v1/chat/message"""

    async def test_send_message_success(self, client: AsyncClient, access_token: str):
        """Sending a valid message should return a response."""
        with patch("app.api.v1.endpoints.chat.get_chat_agent") as mock_agent_fn:
            mock_agent = MagicMock()
            mock_result = MagicMock()
            mock_result.status = MagicMock()
            mock_result.status.value = "success"
            mock_result.output = {"response": "Hello! How can I help?", "intent": "greeting"}
            mock_result.error = None
            mock_agent.execute = AsyncMock(return_value=mock_result)
            mock_agent_fn.return_value = mock_agent

            response = await client.post(
                "/api/v1/chat/message",
                json={"message": "Hello!"},
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert "response" in data
            assert "conversation_id" in data
            assert "intent" in data

    async def test_send_message_empty(self, client: AsyncClient, access_token: str):
        """Sending an empty message should return 400."""
        response = await client.post(
            "/api/v1/chat/message",
            json={"message": ""},
            headers=_auth_header(access_token),
        )
        assert response.status_code == 400
        assert "Empty message" in response.json()["detail"]

    async def test_send_message_missing_field(self, client: AsyncClient, access_token: str):
        """Sending without message field should fail validation."""
        response = await client.post(
            "/api/v1/chat/message",
            json={},
            headers=_auth_header(access_token),
        )
        assert response.status_code == 422

    async def test_send_message_unauthenticated(self, client: AsyncClient):
        """Sending without auth should fail."""
        from app.dependencies.auth import get_auth_context
        override = app.dependency_overrides.pop(get_auth_context, None)
        try:
            response = await client.post(
                "/api/v1/chat/message",
                json={"message": "Hello!"},
            )
            assert response.status_code in (401, 403)
        finally:
            if override:
                app.dependency_overrides[get_auth_context] = override

    async def test_send_message_invalid_token(self, client: AsyncClient):
        """Sending with invalid token should fail."""
        from app.dependencies.auth import get_auth_context
        override = app.dependency_overrides.pop(get_auth_context, None)
        try:
            response = await client.post(
                "/api/v1/chat/message",
                json={"message": "Hello!"},
                headers=_auth_header("bad_token"),
            )
            assert response.status_code == 401
        finally:
            if override:
                app.dependency_overrides[get_auth_context] = override

    async def test_send_message_with_conversation_id(
        self, client: AsyncClient, access_token: str
    ):
        """Sending a message with a conversation_id should use that ID."""
        with patch("app.api.v1.endpoints.chat.get_chat_agent") as mock_agent_fn:
            mock_agent = MagicMock()
            mock_result = MagicMock()
            mock_result.status = MagicMock()
            mock_result.status.value = "success"
            mock_result.output = {"response": "OK", "intent": "unknown"}
            mock_result.error = None
            mock_agent.execute = AsyncMock(return_value=mock_result)
            mock_agent_fn.return_value = mock_agent

            response = await client.post(
                "/api/v1/chat/message",
                json={
                    "message": "Continue",
                    "conversation_id": "my-conv-123",
                },
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["conversation_id"] == "my-conv-123"

    async def test_send_message_agent_error(
        self, client: AsyncClient, access_token: str
    ):
        """When the agent returns an error, it should be reflected in response."""
        with patch("app.api.v1.endpoints.chat.get_chat_agent") as mock_agent_fn:
            mock_agent = MagicMock()
            mock_result = MagicMock()
            mock_result.status = MagicMock()
            mock_result.status.value = "error"
            mock_result.error = "Agent failed to process"
            mock_result.output = {}
            mock_agent.execute = AsyncMock(return_value=mock_result)
            mock_agent_fn.return_value = mock_agent

            response = await client.post(
                "/api/v1/chat/message",
                json={"message": "Do something dangerous"},
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert "Error:" in data["response"]

    async def test_send_message_whitespace_only(
        self, client: AsyncClient, access_token: str
    ):
        """Sending whitespace-only message should return 400."""
        response = await client.post(
            "/api/v1/chat/message",
            json={"message": "   "},
            headers=_auth_header(access_token),
        )
        assert response.status_code == 400

    async def test_send_message_autogenerates_conversation_id(
        self, client: AsyncClient, access_token: str
    ):
        """When no conversation_id provided, one should be auto-generated."""
        with patch("app.api.v1.endpoints.chat.get_chat_agent") as mock_agent_fn:
            mock_agent = MagicMock()
            mock_result = MagicMock()
            mock_result.status = MagicMock()
            mock_result.status.value = "success"
            mock_result.output = {"response": "OK", "intent": "unknown"}
            mock_result.error = None
            mock_agent.execute = AsyncMock(return_value=mock_result)
            mock_agent_fn.return_value = mock_agent

            response = await client.post(
                "/api/v1/chat/message",
                json={"message": "Hello"},
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            # Should have a generated UUID-like conversation_id
            assert data["conversation_id"]
            assert len(data["conversation_id"]) > 0

    async def test_send_message_with_org_context(
        self, client: AsyncClient, db: AsyncSession, test_user: User
    ):
        """Message should include org_id from token if present."""
        token = jwt_manager.create_access_token(
            data={
                "sub": str(test_user.id),
                "email": test_user.email,
                "org_id": 42,
            }
        )
        with patch("app.api.v1.endpoints.chat.get_chat_agent") as mock_agent_fn:
            mock_agent = MagicMock()
            mock_result = MagicMock()
            mock_result.status = MagicMock()
            mock_result.status.value = "success"
            mock_result.output = {"response": "OK", "intent": "unknown"}
            mock_result.error = None
            mock_agent.execute = AsyncMock(return_value=mock_result)
            mock_agent_fn.return_value = mock_agent

            response = await client.post(
                "/api/v1/chat/message",
                json={"message": "Hello org"},
                headers=_auth_header(token),
            )
            assert response.status_code == 200


# ======================================================================
# Chat Agent Initialization
# ======================================================================

@pytest.mark.asyncio
class TestChatAgentInit:
    """Tests for chat agent initialization edge cases."""

    async def test_agent_initializes_only_once(self, client: AsyncClient, access_token: str):
        """get_chat_agent should reuse the same instance."""
        from app.api.v1.endpoints.chat import get_chat_agent
        agent1 = await get_chat_agent()
        agent2 = await get_chat_agent()
        assert agent1 is agent2

    async def test_agent_handles_initialization_error(self):
        """If agent init fails, get_chat_agent should still return agent."""
        import app.api.v1.endpoints.chat as chat_module
        chat_module._chat_agent = None

        with patch.object(
            chat_module.ChatOrchestratorAgent, "initialize",
            side_effect=RuntimeError("Init failed")
        ):
            try:
                agent = await chat_module.get_chat_agent()
                assert agent is not None
            finally:
                # Restore: clear the module-level agent for other tests
                chat_module._chat_agent = None


# ======================================================================
# WebSocket Rate Limiting (unit-style, no async needed)
# ======================================================================

class TestWSRateLimiting:
    """Tests for WebSocket rate-limiting logic (unit-style)."""

    def test_rate_limit_connect_allows_normal(self):
        """_rate_limit_connect should allow normal connection."""
        from app.api.v1.endpoints.chat import _rate_limit_connect
        result = _rate_limit_connect("192.168.1.1")
        assert result is None

    def test_rate_limit_message_allows_normal(self):
        """_rate_limit_message should allow normal messages."""
        from app.api.v1.endpoints.chat import _rate_limit_message
        result = _rate_limit_message("test_conn_1")
        assert result is None

    def test_track_and_disconnect_balance(self):
        """Tracking connect/disconnect should maintain correct counts."""
        from app.api.v1.endpoints.chat import (
            _track_connect, _track_disconnect, _ws_total_concurrent
        )
        import app.api.v1.endpoints.chat as chat_module
        initial = chat_module._ws_total_concurrent
        conn_id = _track_connect("10.0.0.1")
        assert chat_module._ws_total_concurrent == initial + 1
        _track_disconnect("10.0.0.1")
        assert chat_module._ws_total_concurrent == initial

    def test_rate_limit_message_threshold(self):
        """Message rate limiter should block after threshold."""
        from app.api.v1.endpoints.chat import _rate_limit_message, _track_message
        import app.api.v1.endpoints.chat as chat_module

        conn_id = "rate_test_conn"
        chat_module._ws_message_counts[conn_id] = []

        # Send many messages up to the limit
        limit = chat_module._WS_MESSAGES_PER_CONNECTION
        for _ in range(limit):
            result = _rate_limit_message(conn_id)
            assert result is None
            _track_message(conn_id)

        # Next should be rate limited
        result = _rate_limit_message(conn_id)
        assert result is not None
        assert "rate limit exceeded" in result.lower()

        # Cleanup
        chat_module._ws_message_counts.pop(conn_id, None)


# ======================================================================
# Conversation Store (unit-style, no async needed)
# ======================================================================

class TestConversationStore:
    """Tests for the in-memory conversation store."""

    def test_add_and_retrieve_messages(self):
        """Messages should be retrievable after adding."""
        from app.memory.chat_store import ConversationStore
        store = ConversationStore()
        store.add_message("user1", "conv1", "user", "Hello")
        store.add_message("user1", "conv1", "assistant", "Hi there!")
        history = store.get_history("user1", "conv1")
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "Hello"
        assert history[1]["role"] == "assistant"

    def test_user_isolation(self):
        """User A should not see User B conversations."""
        from app.memory.chat_store import ConversationStore
        store = ConversationStore()
        store.add_message("userA", "conv1", "user", "Secret A")
        store.add_message("userB", "conv1", "user", "Secret B")
        history_a = store.get_history("userA", "conv1")
        history_b = store.get_history("userB", "conv1")
        assert len(history_a) == 1
        assert history_a[0]["content"] == "Secret A"
        assert len(history_b) == 1
        assert history_b[0]["content"] == "Secret B"

    def test_clear_conversation(self):
        """Clearing a conversation should remove its messages."""
        from app.memory.chat_store import ConversationStore
        store = ConversationStore()
        store.add_message("user1", "conv1", "user", "Hello")
        store.clear("user1", "conv1")
        history = store.get_history("user1", "conv1")
        assert len(history) == 0

    def test_clear_all_user(self):
        """Clearing all for a user should remove all conversations."""
        from app.memory.chat_store import ConversationStore
        store = ConversationStore()
        store.add_message("user1", "conv1", "user", "Hello")
        store.add_message("user1", "conv2", "user", "Another")
        store.clear_all("user1")
        assert store.get_user_active_count("user1") == 0

    def test_message_cap(self):
        """Store should trim oldest messages when over the limit."""
        from app.memory.chat_store import ConversationStore, MAX_MESSAGES
        store = ConversationStore()
        for i in range(MAX_MESSAGES + 10):
            store.add_message("user1", "conv1", "user", f"Message {i}")
        history = store.get_history("user1", "conv1")
        assert len(history) == MAX_MESSAGES
        # First message should be trimmed; first remaining should be "Message 10"
        assert "Message 10" in history[0]["content"]
