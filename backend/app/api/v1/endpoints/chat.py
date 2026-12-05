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
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.models import AgentExecutionContext
from app.agents.base.types import AgentCapability
from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent
from app.core.rbac import TenantIsolationManager
from app.dependencies import get_auth_context, get_db
from app.dependencies.auth import AuthContext, authenticate_access_token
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


def _track_disconnect(client_ip: str, conn_id: Optional[str] = None) -> None:
    """Remove tracking for a disconnected client and free message history."""
    global _ws_total_concurrent
    _ws_concurrent[client_ip] = max(0, _ws_concurrent[client_ip] - 1)
    _ws_total_concurrent = max(0, _ws_total_concurrent - 1)
    if conn_id is not None:
        _ws_message_counts.pop(conn_id, None)


def _track_message(conn_id: str) -> None:
    """Record a message on this connection."""
    _ws_message_counts[conn_id].append(time.time())

# Singleton agent instance — registered properly in main.py startup
_chat_agent: Optional[ChatOrchestratorAgent] = None


async def get_chat_agent() -> ChatOrchestratorAgent:
    """Return the shared ChatOrchestratorAgent, initializing it on first use.

    initialize() is async and must be awaited inside the running event loop.
    The previous run_until_complete() call always raised RuntimeError under
    FastAPI, leaving _llm as None and forcing regex-only chat.
    """
    global _chat_agent
    if _chat_agent is None:
        agent = ChatOrchestratorAgent()
        try:
            await agent.initialize()
        except Exception as exc:
            logger.warning(
                "ChatOrchestratorAgent initialize() failed; falling back to regex handler: %s",
                exc,
            )
        _chat_agent = agent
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
async def websocket_endpoint(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
) -> None:
    """WebSocket chat endpoint.

    Authentication is via the Sec-WebSocket-Protocol header:
        protocol = "auth,<jwt>"

    Validates token type, JTI blacklist, active/unlocked DB user state,
    tokens_valid_after watermark, and organization access BEFORE accepting.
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

    # Validate token & live DB state BEFORE websocket.accept()
    try:
        payload = await authenticate_access_token(token, db)
        user_id = str(payload["sub"])
        raw_org = payload.get("org_id")
        if raw_org is None:
            await websocket.close(code=4003, reason="Organization context required")
            return
        ws_org_id = int(raw_org)
        if not payload.get("is_superuser"):
            has_access = await TenantIsolationManager.verify_org_access(db, int(user_id), ws_org_id)
            if not has_access:
                await websocket.close(code=4003, reason="Organization access denied")
                return
    except HTTPException as exc:
        await websocket.close(code=4001, reason=str(exc.detail))
        return
    except Exception:
        await websocket.close(code=4001, reason="Authentication failed")
        return

    await websocket.accept(subprotocol="auth")
    conn_id = _track_connect(client_ip)

    store = get_conversation_store()
    agent = await get_chat_agent()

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
            ctx = AgentExecutionContext(
                task_id=str(uuid4()),
                capability=AgentCapability.ORCHESTRATION,
                payload={
                    "message": message,
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "history": store.get_history(user_id, conversation_id),
                },
                organization_id=ws_org_id,
                user_id=int(user_id),
                correlation_id=conversation_id,
                timeout_seconds=120,
            )
            result = await agent.execute(ctx)

            response_text = "I couldn't process that request."
            if result.status.value == "success":
                output = result.output or {}
                response_text = output.get("response", "Done.")
            elif result.error:
                response_text = f"Error: {result.error}"

            # Store assistant response
            store.add_message(user_id, conversation_id, "assistant", response_text)

            await websocket.send_json({
                "type": "response",
                "content": response_text,
                "conversation_id": conversation_id,
            })

    except WebSocketDisconnect:
        logger.info(f"Chat WebSocket disconnected (user: {user_id}, ip: {client_ip})")
    except Exception as e:
        logger.error(f"Chat WebSocket error: {e}")
        try:
            await websocket.send_json({"type": "error", "content": f"Internal error: {e}"})
        except RuntimeError:
            pass
    finally:
        _track_disconnect(client_ip, conn_id)


# ======================================================================
# REST — simple request/response (no streaming)
# ======================================================================


@router.post("/message", response_model=ChatResponse)
async def chat_message(
    request: ChatRequest,
    ctx: AuthContext = Depends(get_auth_context),
) -> ChatResponse:
    """Send a chat message and get a response (REST fallback)."""
    store = get_conversation_store()
    agent = await get_chat_agent()

    conversation_id = request.conversation_id or str(uuid4())
    message = request.message.strip()

    if not message:
        raise HTTPException(status_code=400, detail="Empty message")

    user_sub = str(ctx.user_id)
    store.add_message(user_sub, conversation_id, "user", message)

    ctx_exec = AgentExecutionContext(
        task_id=str(uuid4()),
        capability=AgentCapability.ORCHESTRATION,
        payload={
            "message": message,
            "conversation_id": conversation_id,
            "user_id": user_sub,
            "history": store.get_history(user_sub, conversation_id),
        },
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        correlation_id=conversation_id,
        timeout_seconds=120,
    )
    result = await agent.execute(ctx_exec)

    response_text = "I couldn't process that request."
    intent = "unknown"
    if result.status.value == "success":
        output = result.output or {}
        response_text = output.get("response", "Done.")
        intent = output.get("intent", "unknown")
    elif result.error:
        response_text = f"Error: {result.error}"

    store.add_message(user_sub, conversation_id, "assistant", response_text)

    return ChatResponse(
        response=response_text,
        conversation_id=conversation_id,
        intent=intent,
    )
