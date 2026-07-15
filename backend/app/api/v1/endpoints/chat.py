"""Chat API endpoints — WebSocket for streaming, REST for simple requests.

WebSocket: /api/v1/chat/ws?token=<jwt>
REST:     POST /api/v1/chat/message
"""

import json
import logging
from typing import Optional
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
async def websocket_endpoint(websocket: WebSocket, token: str = "") -> None:
    """WebSocket chat endpoint.

    Query params:
        token: JWT token for authentication
    """
    await websocket.accept()

    if not token:
        await websocket.send_json({"type": "error", "content": "Missing token. Authenticate via ?token=<jwt>"})
        await websocket.close(code=4001)
        return

    # Validate token
    try:
        from app.core.security import jwt_manager
        payload = jwt_manager.decode_token(token)
        if payload is None:
            await websocket.send_json({"type": "error", "content": "Invalid or expired token"})
            await websocket.close(code=4001)
            return
        user_id = payload.get("sub", "unknown")
    except Exception as e:
        await websocket.send_json({"type": "error", "content": f"Auth error: {e}"})
        await websocket.close(code=4001)
        return

    store = get_conversation_store()
    agent = get_chat_agent()

    try:
        while True:
            raw = await websocket.receive_text()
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
            store.add_message(conversation_id, "user", message)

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
                },
                organization_id=0,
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
            store.add_message(conversation_id, "assistant", response_text)

            await websocket.send_json({
                "type": "response",
                "content": response_text,
                "conversation_id": conversation_id,
            })

    except WebSocketDisconnect:
        logger.info(f"Chat WebSocket disconnected (user: {user_id})")
    except Exception as e:
        logger.error(f"Chat WebSocket error: {e}")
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

    store.add_message(conversation_id, "user", message)

    user_sub = current_user.get("sub", "0")
    ctx = AgentExecutionContext(
        task_id=str(uuid4()),
        capability=AgentCapability.ORCHESTRATION,
        payload={
            "message": message,
            "conversation_id": conversation_id,
            "user_id": user_sub,
        },
        organization_id=0,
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

    store.add_message(conversation_id, "assistant", response_text)

    return ChatResponse(
        response=response_text,
        conversation_id=conversation_id,
        intent=intent,
    )
