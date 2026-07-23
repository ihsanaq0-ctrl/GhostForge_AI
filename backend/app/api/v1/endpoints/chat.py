"""Chat API endpoints — WebSocket for streaming, REST for simple requests.

WebSocket: /api/v1/chat/ws?token=<jwt>
REST:     POST /api/v1/chat/message
"""

import asyncio
import json
import logging
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.agents.base.models import AgentExecutionContext
from app.agents.base.types import AgentCapability
from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent
from app.dependencies import get_current_user
from app.memory.chat_store import get_conversation_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

# ======================================================================
# WebSocket rate limiter
# ======================================================================

# Configuration
_WS_CONNECTIONS_PER_IP: int = 10       # max new connections per IP per minute
_WS_MESSAGES_PER_CONNECTION: int = 30   # max messages per connection per minute
_WS_MAX_CONCURRENT: int = 100           # max concurrent connections globally

# Tracking state
_ws_connections: Dict[str, List[float]] = defaultdict(list)   # ip -> [connect_timestamps]
_ws_concurrent: Dict[str, int] = defaultdict(int)              # ip -> active connection count
_ws_total_concurrent: int = 0
_ws_message_counts: Dict[str, List[float]] = defaultdict(list) # conn_id -> [message_timestamps]
_ws_conn_id_counter: int = 0


def _rate_limit_connect(client_ip: str) -> Optional[str]:
    """Check if a new WebSocket connection should be allowed.

    Returns an error message string if rate-limited, or None if allowed.
    """
    global _ws_total_concurrent

    # Global concurrent limit
    if _ws_total_concurrent >= _WS_MAX_CONCURRENT:
        return "Server busy — too many concurrent connections. Try again later."

    # Per-IP concurrent limit
    if _ws_concurrent[client_ip] >= 10:
        return "Too many concurrent connections from your IP."

    # Per-IP connection rate limit
    now = time.time()
    window = now - 60
    conns = _ws_connections[client_ip]
    # Prune old entries
    _ws_connections[client_ip] = [t for t in conns if t > window]
    if len(_ws_connections[client_ip]) >= _WS_CONNECTIONS_PER_IP:
        return f"Too many connection attempts from your IP. Max {_WS_CONNECTIONS_PER_IP} per minute."

    return None


def _rate_limit_message(conn_id: str) -> Optional[str]:
    """Check if a message on this connection should be allowed.

    Returns an error message string if rate-limited, or None if allowed.
    """
    now = time.time()
    window = now - 60
    msgs = _ws_message_counts[conn_id]
    # Prune old entries
    _ws_message_counts[conn_id] = [t for t in msgs if t > window]
    if len(_ws_message_counts[conn_id]) >= _WS_MESSAGES_PER_CONNECTION:
        return f"Message rate limit exceeded. Max {_WS_MESSAGES_PER_CONNECTION} messages per minute."

    return None


def _track_connect(client_ip: str) -> str:
    """Track a new connection and return a unique connection ID."""
    global _ws_conn_id_counter, _ws_total_concurrent
    _ws_conn_id_counter += 1
    conn_id = f"{client_ip}:{_ws_conn_id_counter}"
    _ws_connections[client_ip].append(time.time())
    _ws_concurrent[client_ip] += 1
    _ws_total_concurrent += 1
    return conn_id


def _track_disconnect(client_ip: str) -> None:
    """Remove tracking for a disconnected client."""
    global _ws_total_concurrent
    _ws_concurrent[client_ip] = max(0, _ws_concurrent[client_ip] - 1)
    _ws_total_concurrent = max(0, _ws_total_concurrent - 1)


def _track_message(conn_id: str) -> None:
    """Record a message on this connection."""
    _ws_message_counts[conn_id].append(time.time())

# Singleton agent instance — registered properly in main.py startup
_chat_agent: Optional[ChatOrchestratorAgent] = None


def get_chat_agent() -> ChatOrchestratorAgent:
    global _chat_agent
    if _chat_agent is None:
        import asyncio
        _chat_agent = ChatOrchestratorAgent()
        try:
            asyncio.get_event_loop().run_until_complete(_chat_agent.initialize())
        except RuntimeError:
            pass
    return _chat_agent


# ======================================================================
# Schemas
# ======================================================================


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    intent: str


# ======================================================================
# WebSocket — real-time chat
# ======================================================================


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket chat endpoint.

    Authentication is via the Sec-WebSocket-Protocol header:
        protocol = "auth,<jwt>"

    This avoids exposing the JWT in the URL query string (which gets logged
    by servers and leaked via Referer headers).
    """
    # ── Rate limit: check before accepting ─────────────────────────
    client_ip = websocket.client.host if websocket.client else "unknown"
    limit_reason = _rate_limit_connect(client_ip)
    if limit_reason:
        await websocket.close(code=4001, reason=limit_reason)
        return

    # ── Extract JWT from Sec-WebSocket-Protocol header ─────────────
    token: str = ""
    protocol_header = websocket.headers.get("sec-websocket-protocol", "")
    if protocol_header.startswith("auth,"):
        token = protocol_header[len("auth,"):].strip()

    if not token:
        await websocket.close(code=4001, reason="Missing token. Authenticate via Sec-WebSocket-Protocol: auth,<jwt>")
        return

    await websocket.accept(subprotocol="auth")
    conn_id = _track_connect(client_ip)

    # Validate token
    try:
        from app.core.security import jwt_manager
        payload = jwt_manager.decode_token(token)
        if payload is None:
            await websocket.send_json({"type": "error", "content": "Invalid or expired token"})
            await websocket.close(code=4001)
            _track_disconnect(client_ip)
            return
        user_id = payload.get("sub", "unknown")
    except Exception as e:
        await websocket.send_json({"type": "error", "content": f"Auth error: {e}"})
        await websocket.close(code=4001)
        _track_disconnect(client_ip)
        return

    store = get_conversation_store()
    agent = get_chat_agent()

    try:
        while True:
            # ── Message rate limit ──────────────────────────────────
            msg_limit_reason = _rate_limit_message(conn_id)
            if msg_limit_reason:
                await websocket.send_json({"type": "error", "content": msg_limit_reason})
                continue

            raw = await websocket.receive_text()
            _track_message(conn_id)

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "content": "Invalid JSON"})
                continue

            message = data.get("message", "").strip()
            conversation_id = data.get("conversation_id", str(uuid4()))

            if not message:
                await websocket.send_json({"type": "error", "content": "Empty message"})
                continue

            # Store user message
            store.add_message(user_id, conversation_id, "user", message)

            # Send interim status
            await websocket.send_json({
                "type": "status", "content": "Processing...",
                "conversation_id": conversation_id,
            })

            # Execute via ChatOrchestratorAgent
            ws_org_id = int(payload.get("org_id", 0)) if payload else 0
            ctx = AgentExecutionContext(
                task_id=str(uuid4()),
                capability=AgentCapability.ORCHESTRATION,
                payload={
                    "message": message,
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                },
                organization_id=ws_org_id,
                user_id=int(user_id) if user_id and user_id != "unknown" else 0,
                correlation_id=conversation_id,
                timeout_seconds=120,
            )
            result = await agent.execute(ctx)

            response_text = "I couldn't process that request."
            if result.status.value == "success":
                output = result.output or {}
                response_text = output.get("response", "Done.")
            elif result.error_message:
                response_text = f"Error: {result.error_message}"

            # Store assistant response
            store.add_message(user_id, conversation_id, "assistant", response_text)

            await websocket.send_json({
                "type": "response",
                "content": response_text,
                "conversation_id": conversation_id,
            })

    except WebSocketDisconnect:
        logger.info(f"Chat WebSocket disconnected (user: {user_id}, ip: {client_ip})")
        _track_disconnect(client_ip)
    except Exception as e:
        logger.error(f"Chat WebSocket error: {e}")
        _track_disconnect(client_ip)
        try:
            await websocket.send_json({"type": "error", "content": f"Internal error: {e}"})
        except RuntimeError:
            pass


# ======================================================================
# REST — simple request/response (no streaming)
# ======================================================================


@router.post("/message", response_model=ChatResponse)
async def chat_message(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user),
) -> ChatResponse:
    """Send a chat message and get a response (REST fallback)."""
    store = get_conversation_store()
    agent = get_chat_agent()

    conversation_id = request.conversation_id or str(uuid4())
    message = request.message.strip()

    if not message:
        raise HTTPException(status_code=400, detail="Empty message")

    user_sub = current_user.get("sub", "0")
    store.add_message(user_sub, conversation_id, "user", message)

    # Get org from JWT payload (included when user belongs to an org)
    org_id = current_user.get("org_id", 0)

    ctx = AgentExecutionContext(
        task_id=str(uuid4()),
        capability=AgentCapability.ORCHESTRATION,
        payload={
            "message": message,
            "conversation_id": conversation_id,
            "user_id": user_sub,
        },
        organization_id=org_id,
        user_id=int(user_sub) if user_sub and user_sub != "unknown" else 0,
        correlation_id=conversation_id,
        timeout_seconds=120,
    )
    result = await agent.execute(ctx)

    response_text = "I couldn't process that request."
    intent = "unknown"
    if result.status.value == "success":
        output = result.output or {}
        response_text = output.get("response", "Done.")
        intent = output.get("intent", "unknown")
    elif result.error_message:
        response_text = f"Error: {result.error_message}"

    store.add_message(user_sub, conversation_id, "assistant", response_text)

    return ChatResponse(
        response=response_text,
        conversation_id=conversation_id,
        intent=intent,
    )
