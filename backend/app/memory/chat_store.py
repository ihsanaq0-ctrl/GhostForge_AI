"""Conversation memory store — ephemeral chat history.

Each conversation is identified by a conversation_id and stores
the last N messages with timestamps. TTL-based eviction removes
idle conversations.
"""

import time
from typing import Any, Dict, List, Optional

TTL_SECONDS: int = 3600  # 1 hour of inactivity = eviction
MAX_MESSAGES: int = 50    # keep last 50 messages per conversation


class ConversationStore:
    """In-memory conversation history with per-conversation TTL."""

    def __init__(self) -> None:
        self._conversations: Dict[str, Dict[str, Any]] = {}

    def add_message(self, conversation_id: str, role: str, content: str) -> None:
        """Add a message to the conversation history."""
        now = time.time()
        conv = self._conversations.get(conversation_id)
        if conv is None:
            conv = {"messages": [], "created_at": now}
            self._conversations[conversation_id] = conv

        conv["last_accessed"] = now
        conv["messages"].append({
            "role": role,
            "content": content,
            "timestamp": now,
        })

        # Trim oldest messages if over the limit
        if len(conv["messages"]) > MAX_MESSAGES:
            conv["messages"] = conv["messages"][-MAX_MESSAGES:]

    def get_history(self, conversation_id: str) -> List[Dict[str, str]]:
        """Get message history for a conversation (evicts stale)."""
        self._evict_stale()
        conv = self._conversations.get(conversation_id)
        if conv is None:
            return []
        conv["last_accessed"] = time.time()
        return conv["messages"]

    def clear(self, conversation_id: str) -> None:
        """Clear a conversation's history."""
        self._conversations.pop(conversation_id, None)

    def get_active_count(self) -> int:
        """Number of non-stale conversations."""
        self._evict_stale()
        return len(self._conversations)

    def _evict_stale(self) -> None:
        """Remove conversations that have been idle past TTL."""
        now = time.time()
        stale = [
            cid for cid, conv in self._conversations.items()
            if now - conv.get("last_accessed", conv.get("created_at", 0)) > TTL_SECONDS
        ]
        for cid in stale:
            del self._conversations[cid]


# Singleton
_conversation_store: Optional[ConversationStore] = None


def get_conversation_store() -> ConversationStore:
    global _conversation_store
    if _conversation_store is None:
        _conversation_store = ConversationStore()
    return _conversation_store
