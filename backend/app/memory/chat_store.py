"""Conversation memory store — ephemeral chat history.

Each conversation is identified by a (user_id, conversation_id) pair and
stores the last N messages with timestamps. TTL-based eviction removes
idle conversations. User isolation prevents user A accessing user B's
conversations.
"""

import time
from typing import Any, Dict, List, Optional

TTL_SECONDS: int = 3600  # 1 hour of inactivity = eviction
MAX_MESSAGES: int = 50    # keep last 50 messages per conversation


class ConversationStore:
    """In-memory conversation history with per-conversation TTL.

    Conversations are keyed by ``user_id`` then ``conversation_id`` so
    that each user's conversations are isolated from each other.
    """

    def __init__(self) -> None:
        self._conversations: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def _ns(self, user_id: str) -> Dict[str, Dict[str, Any]]:
        """Get or create the namespace dict for *user_id*."""
        if user_id not in self._conversations:
            self._conversations[user_id] = {}
        return self._conversations[user_id]

    def add_message(self, user_id: str, conversation_id: str, role: str, content: str) -> None:
        """Add a message to a user's conversation history."""
        ns = self._ns(user_id)
        now = time.time()
        conv = ns.get(conversation_id)
        if conv is None:
            conv = {"messages": [], "created_at": now}
            ns[conversation_id] = conv

        conv["last_accessed"] = now
        conv["messages"].append({
            "role": role,
            "content": content,
            "timestamp": now,
        })

        # Trim oldest messages if over the limit
        if len(conv["messages"]) > MAX_MESSAGES:
            conv["messages"] = conv["messages"][-MAX_MESSAGES:]

    def get_history(self, user_id: str, conversation_id: str) -> List[Dict[str, str]]:
        """Get message history for a user's conversation (evicts stale)."""
        self._evict_stale()
        ns = self._conversations.get(user_id, {})
        conv = ns.get(conversation_id)
        if conv is None:
            return []
        conv["last_accessed"] = time.time()
        return conv["messages"]

    def clear(self, user_id: str, conversation_id: str) -> None:
        """Clear a user's conversation history."""
        ns = self._conversations.get(user_id, {})
        ns.pop(conversation_id, None)

    def clear_all(self, user_id: str) -> None:
        """Clear all conversations for a user."""
        self._conversations.pop(user_id, None)

    def get_active_count(self) -> int:
        """Number of non-stale conversations across all users."""
        self._evict_stale()
        return sum(len(ns) for ns in self._conversations.values())

    def get_user_active_count(self, user_id: str) -> int:
        """Number of non-stale conversations for a specific user."""
        self._evict_stale()
        return len(self._conversations.get(user_id, {}))

    def _evict_stale(self) -> None:
        """Remove conversations that have been idle past TTL."""
        now = time.time()
        for uid, ns in list(self._conversations.items()):
            stale = [
                cid for cid, conv in ns.items()
                if now - conv.get("last_accessed", conv.get("created_at", 0)) > TTL_SECONDS
            ]
            for cid in stale:
                del ns[cid]
            # Clean up empty user namespaces
            if not ns:
                del self._conversations[uid]


# Singleton
_conversation_store: Optional[ConversationStore] = None


def get_conversation_store() -> ConversationStore:
    global _conversation_store
    if _conversation_store is None:
        _conversation_store = ConversationStore()
    return _conversation_store
