# GhostForge AI — Chat Orchestrator Agent
#
# The primary interface agent for natural-language control of the platform.
# Parses user goals into tasks, routes to tools/agents/orchestrator, and
# synthesizes results back into human-readable responses.
#
# ponytail: Intent parsing starts with regex/keyword matching (deterministic,
# testable). Swap for LLM-based classifier in Phase 4 when an LLM service
# is available.

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4, UUID

from app.agents.base.agent import BaseAgent
from app.agents.base.models import (
    AgentExecutionContext,
    AgentExecutionResult,
    AgentHealthReport,
    AgentMetadata,
)
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.orchestrator.base.models import OrchestrationTask
from app.orchestrator.base.types import TaskType

logger = logging.getLogger(__name__)

# ======================================================================
# Intent patterns — regex mapping NL phrases → (intent, TaskType)
# ======================================================================

_INTENT_PATTERNS: List[tuple[re.Pattern, str, Optional[TaskType]]] = [
    # --- Platform control ---
    (re.compile(r"(?:show|what is|display)\s*(?:the\s+)?(?:health|status)"), "status", None),
    (re.compile(r"(?:show|list|display)\s*(?:the\s+)?(?:agents?|tools?)"), "list_agents", None),
    (re.compile(r"(?:deploy|set up|install|start)\s+(wazuh|velociraptor|misp|metasploit|gophish)"), "deploy_service", None),
    (re.compile(r"(?:tear down|stop|remove|uninstall)\s+(wazuh|velociraptor|misp)"), "teardown_service", None),
    (re.compile(r"(?:what'?s?\s+deployed|show deployments|list active)"), "list_deployments", None),

    # --- Security operations ---
    (re.compile(r"(?:investigate|analyze|look up|check)\s+(?:IP\s+)?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"), "investigate_ip", TaskType.THREAT_INTEL),
    (re.compile(r"(?:scan|audit|check)\s+(?:IP\s+)?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"), "scan_ip", TaskType.VULNERABILITY_ASSESSMENT),
    (re.compile(r"(?:secure|harden|protect)\s+(?:my\s+)?(?:network|company|system)"), "secure_network", TaskType.VULNERABILITY_ASSESSMENT),
    (re.compile(r"(?:run|execute|launch)\s+(?:a\s+)?(?:phishing\s+)?campaign"), "phishing_campaign", TaskType.RED_TEAM),
    (re.compile(r"(?:check|look up)\s+(?:the\s+)?(?:hash|file)\s+([a-fA-F0-9]{32,64})"), "check_hash", TaskType.THREAT_INTEL),
    (re.compile(r"(?:list|show)\s+(?:alerts?|incidents?)"), "list_alerts", TaskType.ALERT),
    (re.compile(r"(?:list|show)\s+(?:findings?|results?)"), "list_findings", None),

    # --- Memory / knowledge ---
    (re.compile(r"(?:what do you know about|remember|find|search for)\s+(.+)"), "query_memory", None),
    (re.compile(r"(?:what|show me)\s+(?:was|were|are)\s+(?:the\s+)?(?:results?|findings?)\s+(?:for|from)\s+(.+)"), "query_memory", None),

    # --- Help / information ---
    (re.compile(r"(?:help|what can you do|commands?)"), "help", None),
    (re.compile(r"(?:deploy everything|full\s+platform|full\s+setup)"), "deploy_full", None),
]

# ── Destructive actions that require user confirmation ────────────────
_DESTRUCTIVE_INTENTS = {
    "deploy_service",
    "teardown_service",
    "deploy_full",
    "scan_ip",
    "vuln_scan",
    "secure_network",
    "phishing_campaign",
}

_CONFIRMATION_PATTERN = re.compile(r"^\s*(yes|yeah|y|confirm|proceed|do it|go ahead|deploy|run)\s*$", re.IGNORECASE)
_DENIAL_PATTERN = re.compile(r"^\s*(no|nope|n|cancel|stop|abort|don't|dont|never mind)\s*$", re.IGNORECASE)

_CONFIRMATION_PROMPTS = {
    "deploy_service": "This will download a Docker image and start a container on your system. Proceed?",
    "teardown_service": "This will stop and remove a running Docker container, potentially losing data. Proceed?",
    "deploy_full": "This will deploy the full platform stack (6+ containers). This may use significant resources. Proceed?",
    "scan_ip": "This will run an active network scan against the target. Only scan systems you own or have permission to test. Proceed?",
    "vuln_scan": "This will run a vulnerability scan against the target. Only scan systems you own or have permission to test. Proceed?",
    "secure_network": "This will run a multi-step security assessment including active scanning. Only scan systems you own or have permission to test. Proceed?",
    "phishing_campaign": "This will launch a phishing simulation campaign. Ensure you have proper authorization. Proceed?",
}

_RESPONSE_HELP = """Here's what I can do:

**🔍 Security Operations**
- `investigate IP 8.8.8.8` — Threat intel on an IP address
- `scan IP 10.0.0.1` — Vulnerability scan a target
- `check hash abc123...` — Look up a file hash
- `secure my company network` — Full security assessment
- `show alerts` — List recent alerts

**🛠️ Tool Management**
- `deploy wazuh` — Deploy a Wazuh SIEM container
- `deploy everything` — Deploy the full platform stack
- `what's deployed?` — Show active deployments
- `tear down misp` — Remove a deployed service

**💾 Knowledge**
- `what do you know about X` — Search past findings
- `show status` — Platform health

**🗣️ Just ask!** I understand plain language — try describing what you want to do."""


# ======================================================================
# Parsing helpers
# ======================================================================


def _parse_intent(message: str) -> tuple[str, Optional[TaskType], Dict[str, Any]]:
    """Match a message against known intent patterns.

    Returns:
        Tuple of (intent_name, task_type_or_None, extracted_params_dict)
    """
    msg_lower = message.strip().lower()
    params: Dict[str, Any] = {}

    for pattern, intent, task_type in _INTENT_PATTERNS:
        match = pattern.search(msg_lower)
        if match:
            groups = match.groups()
            if groups:
                params["target"] = groups[0]
            return intent, task_type, params

    # Fallback: if it looks like a question or request about a specific topic,
    # treat it as a memory query
    if re.search(r"(?:what|how|why|when|where|is|are|can|tell|show|find|search)", msg_lower):
        return "query_memory", None, {"target": message.strip()}

    return "unknown", None, {}


def _get_capability_for_intent(intent: str) -> Optional[AgentCapability]:
    """Map intent to an AgentCapability for direct agent routing."""
    mapping = {
        "investigate_ip": AgentCapability.IOC_ENRICHMENT,
        "check_hash": AgentCapability.IOC_ENRICHMENT,
        "phishing_campaign": AgentCapability.PHISHING,
        "secure_network": AgentCapability.VULNERABILITY_SCAN,
        "scan_ip": AgentCapability.RECON,
        "list_alerts": AgentCapability.LOG_ANALYSIS,
        "list_findings": AgentCapability.REPORT_GENERATION,
    }
    return mapping.get(intent)


# ======================================================================
# ChatOrchestratorAgent
# ======================================================================


class ChatOrchestratorAgent(BaseAgent):
    """AI chatbot agent — natural language control of the GhostForge platform.

    Uses LLM for intent classification with regex fallback. Can directly
    invoke tools, dispatch to agents, submit orchestrator tasks, and
    proactively suggest follow-up actions.
    """

    AGENT_TYPE = AgentType.ORCHESTRATOR
    AGENT_CAPABILITIES = [
        AgentCapability.ORCHESTRATION,
        AgentCapability.REPORT_GENERATION,
    ]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        metadata = AgentMetadata(
            name="chat_orchestrator",
            description="Chat orchestrator — natural language control of all agents, tools, and deployments",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["orchestrator", "chat", "nlp"],
        )
        super().__init__(metadata)
        self._conversation_store: Optional[Any] = None
        self._llm: Optional[Any] = None
        # Track pending confirmations: {conversation_id: (intent, task_type, params)}
        self._pending_confirmations: Dict[str, Tuple[str, Any, Dict]] = {}

    async def initialize(self) -> None:
        """Initialize chat orchestrator resources — auto-installs Ollama if needed."""
        from app.services.llm import get_llm_provider, ensure_ollama

        # Try to auto-install & start Ollama (non-blocking — graceful failure)
        try:
            available = await ensure_ollama(timeout=90)
            if available:
                logger.info("Ollama is available — enabling LLM-powered chatbot")
            else:
                logger.info("Ollama not available — chatbot will use regex-only mode")
        except Exception as e:
            logger.warning(f"Ollama auto-setup failed: {e}")

        # Initialize LLM provider (uses Ollama if reachable, mock otherwise)
        try:
            self._llm = get_llm_provider()
            logger.info(f"ChatOrchestratorAgent initialized with LLM: {type(self._llm).__name__}")
        except Exception as e:
            logger.warning(f"LLM provider unavailable, using regex-only: {e}")
            self._llm = None

    # ------------------------------------------------------------------
    # Public execution entry point
    # ------------------------------------------------------------------

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Process a user message and return a response.

        Uses LLM for intent classification with regex fallback.
        """
        self._mark_busy(str(context.task_id))

        try:
            payload = context.payload or {}
            message = payload.get("message", "")

            if not message:
                return self._response(
                    "I didn't receive a message. What would you like to do?",
                    context=context,
                )

            # ── Check for pending confirmation (scoped to org + user + conversation) ─
            conversation_id = str(payload.get("conversation_id", ""))
            confirm_key = (context.organization_id, context.user_id, conversation_id)
            pending = self._pending_confirmations.pop(confirm_key, None)

            if pending is not None:
                stored_intent, stored_task_type, stored_params = pending
                if _CONFIRMATION_PATTERN.match(message.strip()):
                    # User confirmed — execute the destructive action
                    self._logger.info(f"User confirmed destructive action: {stored_intent}")
                    response = await self._handle_intent(
                        stored_intent,
                        stored_task_type,
                        stored_params,
                        payload,
                        organization_id=context.organization_id,
                        user_id=context.user_id,
                    )
                    return self._build_result(
                        context=context,
                        status=ExecutionStatus.SUCCESS,
                        output={"response": response, "intent": stored_intent, "message": message},
                    )
                elif _DENIAL_PATTERN.match(message.strip()):
                    response = "Cancelled. No action was taken."
                    return self._build_result(
                        context=context,
                        status=ExecutionStatus.SUCCESS,
                        output={"response": response, "intent": "cancelled", "message": message},
                    )
                else:
                    # Unclear response — put the confirmation back and ask again
                    self._pending_confirmations[confirm_key] = pending
                    prompt = _CONFIRMATION_PROMPTS.get(stored_intent, "Are you sure?")
                    response = f"⚠️ **Confirmation required.**\n{prompt}\n\n*Reply with 'yes' to proceed or 'no' to cancel.*"
                    return self._build_result(
                        context=context,
                        status=ExecutionStatus.SUCCESS,
                        output={"response": response, "intent": "confirm", "message": message},
                    )

            # Phase 4: Try LLM first, fall back to regex
            intent, task_type, params = await self._classify_intent(message)

            self._logger.info(
                "Chat intent classified",
                extra={"intent": intent, "task_type": str(task_type) if task_type else None, "user_message": message[:80]},
            )

            # ── Destructive action confirmation gate ──────────────────
            if intent in _DESTRUCTIVE_INTENTS:
                prompt = _CONFIRMATION_PROMPTS.get(intent, "Are you sure you want to proceed?")
                self._pending_confirmations[confirm_key] = (intent, task_type, params)
                response = f"⚠️ **Confirmation required.**\n{prompt}\n\n*Reply with 'yes' to proceed or 'no' to cancel.*"
                return self._build_result(
                    context=context,
                    status=ExecutionStatus.SUCCESS,
                    output={"response": response, "intent": "confirm", "message": message},
                )

            response = await self._handle_intent(
                intent,
                task_type,
                params,
                payload,
                organization_id=context.organization_id,
                user_id=context.user_id,
            )

            # Phase 4: Proactive follow-up suggestion
            followup = await self._suggest_followup(intent, response, message)
            if followup:
                response += f"\n\n💡 **Suggestion:** {followup}"

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output={
                    "response": response,
                    "intent": intent,
                    "message": message,
                },
            )
        except Exception as e:
            self._logger.error(f"Chat execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                output={
                    "response": f"Sorry, I ran into an error: {e}",
                    "intent": "error",
                    "message": context.payload.get("message", ""),
                },
            )

    async def _classify_intent(self, message: str) -> tuple[str, Optional[TaskType], Dict[str, Any]]:
        """Classify intent — try LLM first, fall back to regex."""
        from app.orchestrator.base.types import TaskType

        # Try LLM
        if self._llm:
            try:
                classification = await self._llm.classify_intent(message)
                if classification.intent != "unknown" and classification.confidence > 0.3:
                    msg_lower = message.lower()
                    # Guard against small-model overconfidence: platform commands
                    # must mention their keywords, otherwise treat as conversation.
                    _STATUS_WORDS = ("status", "health", "uptime", "platform", "system ok", "dashboard")
                    _AGENTS_WORDS = ("agent", "tool", "registered", "capabilities")
                    _MEMORY_WORDS = ("what do you know", "remember", "past findings", "previous results",
                                     "what was found", "show findings", "search memory", "history of")
                    if classification.intent == "status" and not any(w in msg_lower for w in _STATUS_WORDS):
                        classification.intent = "general_chat"
                    elif classification.intent == "list_agents" and not any(w in msg_lower for w in _AGENTS_WORDS):
                        classification.intent = "general_chat"
                    elif classification.intent == "query_memory" and not any(w in msg_lower for w in _MEMORY_WORDS):
                        classification.intent = "general_chat"

                    if classification.intent == "general_chat":
                        return classification.intent, None, {"target": classification.target}
                    tt = None
                    if classification.task_type:
                        try:
                            tt = TaskType(classification.task_type)
                        except (ValueError, TypeError):
                            pass
                    return classification.intent, tt, {"target": classification.target, **classification.parameters}
            except Exception as e:
                self._logger.warning(f"LLM intent classification failed, using regex: {e}")

        # Fallback to regex
        return _parse_intent(message)

    # ------------------------------------------------------------------
    # Intent handlers
    # ------------------------------------------------------------------

    async def _handle_intent(
        self,
        intent: str,
        task_type: Optional[TaskType],
        params: Dict[str, Any],
        payload: Dict[str, Any],
        organization_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> str:
        """Route an intent to its handler."""
        if intent in ("general_chat", "unknown", "help") and self._llm:
            # Prefer a real LLM reply for conversation, identity, jokes, etc.
            # Only fall back to the static command sheet when no LLM exists.
            reply = await self._handle_general_chat(params, payload)
            if reply:
                return reply
            if intent == "help":
                return _RESPONSE_HELP

        handler_map = {
            "status": self._handle_status,
            "list_agents": self._handle_list_agents,
            "list_findings": self._handle_query_memory,
            "query_memory": self._handle_query_memory,
            "help": lambda: _RESPONSE_HELP,
            "unknown": lambda: _RESPONSE_HELP,
        }

        handler = handler_map.get(intent)
        if handler:
            # Lambdas in handler_map are plain sync callables returning str;
            # bound async methods must be awaited. Handle both safely.
            if intent in ("query_memory", "list_findings"):
                return await handler(params, organization_id=organization_id)
            result = handler()
            if hasattr(result, "__await__"):
                return await result
            return result

        # Multi-step goal decomposition (LLM-powered)
        if intent == "secure_network":
            return await self._handle_decompose_goal(
                intent, task_type, params, organization_id=organization_id
            )

        # Offensive intent gate
        if intent == "phishing_campaign":
            from app.core.config import settings
            if not settings.UNSAFE_FEATURES_ENABLED:
                return "Offensive / phishing simulation campaigns are disabled until UNSAFE_FEATURES_ENABLED is true."

        # Direct tool invocation
        if intent in ("check_hash", "scan_ip", "vuln_scan") or (self._llm and intent in ("investigate_ip",)):
            tool_result = await self._handle_invoke_tool(intent, params, organization_id=organization_id)
            if tool_result:
                return tool_result

        # Capability-based agent dispatch
        capability = _get_capability_for_intent(intent)
        if capability and task_type:
            return await self._dispatch_to_agent(
                intent, task_type, params, capability,
                organization_id=organization_id, user_id=user_id,
            )
        if task_type:
            return await self._dispatch_to_orchestrator(
                intent, task_type, params, organization_id=organization_id
            )
        if intent in ("deploy_service", "teardown_service", "list_deployments", "deploy_full"):
            return await self._handle_deployment(intent, params)

        # LLM-powered catch-all for unrecognized requests
        if self._llm:
            try:
                response = await self._llm.synthesize_response(
                    [{"intent": intent, "parameters": params, "task_type": str(task_type) if task_type else "unknown"}],
                    payload.get("message", ""),
                )
                if response:
                    return response
            except Exception:
                pass

        return _RESPONSE_HELP

    # ------------------------------------------------------------------
    # Handler implementations
    # ------------------------------------------------------------------

    async def _handle_general_chat(self, params: Dict[str, Any], payload: Dict[str, Any]) -> Optional[str]:
        """Free-form conversational reply via the LLM (not a platform command)."""
        if not self._llm:
            return None
        message = payload.get("message", "") or params.get("target", "")
        history = payload.get("history") or []
        try:
            chat = getattr(self._llm, "chat", None)
            if chat is None:
                return None
            return await chat(message, history)
        except Exception as e:
            self._logger.warning(f"General chat failed: {e}")
            return None

    async def _handle_status(self) -> str:
        """Report platform health."""
        from app.tools.registry.registry import ToolRegistry
        from app.agents.registry.registry import AgentRegistry
        from app.orchestrator.manager.orchestrator import Orchestrator

        try:
            tool_registry = await ToolRegistry.get_instance()
            tool_stats = await tool_registry.get_registry_stats()
            agent_registry = AgentRegistry.get_instance()
            agent_stats = await agent_registry.get_registry_stats()
            orchestrator = await Orchestrator.get_instance()
            orch_health = await orchestrator.health_check()
            orch_stats = orch_health.get("statistics", {})

            lines = [
                "**🤖 Platform Status**\n",
                f"**Tools:** {tool_stats.get('total_tools', 0)} registered",
                f"**Agents:** {agent_stats.get('total_agents', 0)} registered",
                f"**Orchestrator:** {orch_stats.get('total_tasks', 0)} total tasks",
                f"  - Active: {orch_stats.get('active_tasks', 0)}",
                f"  - Completed: {orch_stats.get('completed_tasks', 0)}",
                f"  - Failed: {orch_stats.get('failed_tasks', 0)}",
            ]
            return "\n".join(lines)
        except Exception as e:
            return f"Could not retrieve platform status: {e}"

    async def _handle_list_agents(self) -> str:
        """List all registered agents and tools."""
        from app.agents.registry.registry import AgentRegistry

        try:
            agent_registry = getattr(self, "agent_registry", None) or AgentRegistry.get_instance()
            agents = await agent_registry.list_agents()
            tool_list = await self._list_tools()

            lines = [f"**{len(agents)} Agents Registered:**"]
            for a in agents:
                status = "✅" if a.enabled else "❌"
                lines.append(f"  {status} **{a.name}** — {a.agent_type.value} ({', '.join(c.value for c in a.capabilities)})")

            lines.append(f"\n**Available Tools:** {tool_list}")
            return "\n".join(lines)
        except Exception as e:
            return f"Could not list agents: {e}"

    async def _list_tools(self) -> str:
        """Get a summary string of available tools."""
        from app.tools.registry.registry import ToolRegistry
        try:
            tool_registry = await ToolRegistry.get_instance()
            tools = await tool_registry.list_tools(enabled_only=True)
            names = [t.name for t in tools[:20]]
            count = len(tools)
            extra = f" and {count - 20} more" if count > 20 else ""
            return ", ".join(names[:20]) + extra if names else "none"
        except Exception:
            return "unavailable"

    async def _dispatch_to_agent(
        self,
        intent: str,
        task_type: TaskType,
        params: Dict[str, Any],
        capability: AgentCapability,
        organization_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> str:
        """Find a matching agent by capability and execute it directly."""
        from app.agents.registry.registry import AgentRegistry

        if organization_id is None or user_id is None:
            return "Organization and user context required to execute agents."

        try:
            agents = await AgentRegistry.get_instance().find_agents_by_capability(
                capability, available_only=True
            )
            if not agents:
                return f"No available agent found for {capability.value}."

            agent = agents[0]
            ctx = AgentExecutionContext(
                task_id=str(uuid4()),
                capability=capability,
                payload={"task_type": task_type.value, "description": params.get("target", ""), "parameters": params},
                organization_id=organization_id,
                user_id=user_id,
                correlation_id=str(uuid4()),
                timeout_seconds=120,
            )
            result = await agent.execute(ctx)

            if result.status == ExecutionStatus.SUCCESS:
                output = result.output or {}
                summary = output.get("summary", "")
                findings = output.get("findings", output)
                if summary:
                    return f"**{intent.replace('_', ' ').title()}:**\n{summary}"
                return f"**{intent.replace('_', ' ').title()}:**\n{findings}"
            return f"Agent returned status: {result.status.value}" + (f" — {result.error}" if result.error else "")

        except Exception as e:
            return f"Error dispatching to agent: {e}"

    async def _dispatch_to_orchestrator(
        self,
        intent: str,
        task_type: TaskType,
        params: Dict[str, Any],
        organization_id: Optional[int] = None,
    ) -> str:
        """Submit a task to the Orchestrator pipeline."""
        from app.orchestrator.manager.orchestrator import Orchestrator
        from app.orchestrator.base.models import OrchestrationTask

        try:
            target = params.get("target", "")
            orchestrator = await Orchestrator.get_instance()
            task = OrchestrationTask(
                task_type=task_type,
                title=f"Chat: {intent.replace('_', ' ').title()}",
                description=f"Auto-generated from chat intent '{intent}': {target}",
                organization_id=organization_id,
                priority=50,
                context={"source": "chat", "intent": intent, "target": target},
            )
            result = await orchestrator.submit_task(task)

            if result.success:
                out = f"**Task Completed** (confidence: {result.confidence_score:.0%})\n"
                if result.summary:
                    out += f"{result.summary}\n"
                if result.findings:
                    out += f"\n**Findings:**\n{result.findings}"
                if result.recommendations:
                    out += f"\n\n**Recommendations:**\n" + "\n".join(f"- {r}" for r in result.recommendations[:5])
                return out

            return f"Task completed with issues: {result.error_message or 'Unknown error'}"

        except Exception as e:
            return f"Error during orchestration: {e}"

    async def _handle_deployment(self, intent: str, params: Dict[str, Any]) -> str:
        """Handle deploy/teardown requests via DeployerTool."""
        from app.core.config import settings
        from app.tools.registry.registry import ToolRegistry
        from app.tools.base.models import ToolExecutionRequest

        if not settings.UNSAFE_FEATURES_ENABLED:
            return "Deployment tools are disabled until UNSAFE_FEATURES_ENABLED is true."

        target = params.get("target", "")

        try:
            registry = await ToolRegistry.get_instance()
            deployer = await registry.get_tool_by_name("deployer")
            if not deployer:
                return "Deployer tool is not available — is Docker running?"

            if intent == "deploy_full":
                services = ["wazuh", "velociraptor", "misp", "metasploit", "gophish", "ollama"]
                results = []
                for svc in services:
                    req = ToolExecutionRequest(tool_name="deployer", action="deploy", parameters={"service": svc})
                    result = await deployer.execute(req)
                    msg = result.normalized_output.get("message", svc)
                    icon = "✅" if result.status.value == "success" else "❌"
                    results.append(f"{icon} {msg}")
                    await asyncio.sleep(2)  # brief pause between deploys
                return "**Full Platform Deployment:**\n" + "\n".join(results)

            if intent == "deploy_service":
                if not target:
                    return "Which service should I deploy? Available: wazuh, velociraptor, misp, metasploit, gophish, ollama"
                req = ToolExecutionRequest(tool_name="deployer", action="deploy", parameters={"service": target})
                result = await deployer.execute(req)
                return result.normalized_output.get("message", f"Deployment {target}: {result.status.value}")

            if intent == "teardown_service":
                if not target:
                    return "Which service should I tear down?"
                req = ToolExecutionRequest(tool_name="deployer", action="teardown", parameters={"service": target})
                result = await deployer.execute(req)
                return result.normalized_output.get("message", f"Teardown {target}: {result.status.value}")

            if intent == "list_deployments":
                req = ToolExecutionRequest(tool_name="deployer", action="list", parameters={})
                result = await deployer.execute(req)
                deps = result.normalized_output.get("deployments", [])
                if not deps:
                    return "No active deployments."
                lines = [f"**{len(deps)} Active Deployment(s):**\n"]
                for d in deps:
                    icon = "🟢" if d.get("status") == "running" else "🔴"
                    lines.append(f"{icon} **{d['name']}** — {d['status']} (up: {d.get('uptime_hours', '?')}h)")
                return "\n".join(lines)

            return f"Unknown deployment action: {intent}"

        except Exception as e:
            return f"Deployment error: {e}"

    # ------------------------------------------------------------------
    # Phase 4: Direct tool invocation
    # ------------------------------------------------------------------

    async def _handle_invoke_tool(
        self,
        intent: str,
        params: Dict[str, Any],
        organization_id: Optional[int] = None,
    ) -> Optional[str]:
        """Invoke a tool directly via ToolRegistry."""
        from app.tools.registry.registry import ToolRegistry

        target = params.get("target", "")

        # Active scanning intents require fail-closed Rules of Engagement verification
        if intent in ("scan_ip", "scan_full", "os_detection", "vuln_scan"):
            if not organization_id:
                return "Target scan blocked: organization context is required to verify Rules of Engagement."
            try:
                from app.db.session import AsyncSessionLocal
                from app.repositories.rules_of_engagement import RuleOfEngagementRepository

                async with AsyncSessionLocal() as session:
                    roe_repo = RuleOfEngagementRepository(session)
                    if not await roe_repo.is_target_approved(organization_id, str(target)):
                        return f"Target '{target}' is not approved in the Rules of Engagement."
            except Exception as e:
                return f"Target scan blocked: Rules of Engagement verification unavailable ({e})."

        # Map intent → (tool_name, action, param_key)
        tool_map: Dict[str, tuple] = {
            "check_hash": ("otx", "lookup_ioc", "value"),
            "investigate_ip": ("abuseipdb", "check_ip", "ip"),
            "scan_ip": ("nmap", "quick_scan", "target"),
            "scan_full": ("nmap", "full_scan", "target"),
            "os_detection": ("nmap", "os_detection", "target"),
            "vuln_scan": ("nuclei", "scan_target", "target"),
            "scan_malware": ("yara", "scan_file", "target"),
            "memory_forensics": ("volatility", "list_processes", "dump"),
        }

        mapping = tool_map.get(intent)
        if not mapping:
            return None

        tool_name, action, param_key = mapping
        tool_params = {param_key: target}
        if intent == "check_hash":
            tool_params["type"] = "hash"

        try:
            registry = await ToolRegistry.get_instance()
            tool = await registry.get_tool_by_name(tool_name)
            if not tool:
                return f"Tool '{tool_name}' not available."

            from app.tools.base.models import ToolExecutionRequest
            req = ToolExecutionRequest(
                tool_name=tool_name,
                action=action,
                parameters=tool_params,
            )
            result = await tool.execute(req)

            if result.status.value == "success":
                output = result.normalized_output or {}
                msg = output.get("message", str(result.raw_output or "")[:500])
                return f"**{tool_name.title()} result for {target}:**\n{msg}"
            return f"Tool returned: {result.status.value}" + (f" — {result.error}" if result.error else "")

        except Exception as e:
            self._logger.warning(f"Tool invocation failed: {e}")
            return None

    # ------------------------------------------------------------------
    # Phase 4: Multi-step goal decomposition
    # ------------------------------------------------------------------

    async def _handle_decompose_goal(
        self,
        intent: str,
        task_type: Optional[TaskType],
        params: Dict[str, Any],
        organization_id: Optional[int] = None,
    ) -> str:
        """Break high-level goals into sub-tasks using LLM, then execute sequentially."""
        from app.orchestrator.manager.orchestrator import Orchestrator
        from app.orchestrator.base.models import OrchestrationTask

        if not self._llm:
            # Fallback: single orchestrator task
            return await self._dispatch_to_orchestrator(
                intent,
                task_type or TaskType.VULNERABILITY_ASSESSMENT,
                params,
                organization_id=organization_id,
            )

        message = params.get("target", intent.replace("_", " "))
        steps = await self._llm.decompose_goal(f"User wants to: {message}")

        if not steps:
            return await self._dispatch_to_orchestrator(
                intent,
                task_type or TaskType.VULNERABILITY_ASSESSMENT,
                params,
                organization_id=organization_id,
            )

        results = []
        try:
            orchestrator = await Orchestrator.get_instance()
            for i, step in enumerate(steps):
                step_type_str = step.get("task_type", "investigation")
                try:
                    st = TaskType(step_type_str)
                except (ValueError, TypeError):
                    st = TaskType.INVESTIGATION

                task = OrchestrationTask(
                    task_type=st,
                    title=f"Step {step.get('step', i+1)}: {step.get('description', '')[:60]}",
                    description=step.get("description", ""),
                    organization_id=organization_id,
                    priority=50,
                    context={"source": "chat_decompose", "parent_intent": intent},
                )
                result = await orchestrator.submit_task(task)
                results.append({
                    "step": i + 1,
                    "description": step.get("description", ""),
                    "success": result.success,
                    "summary": result.summary or "",
                    "findings": result.findings,
                })

            # Synthesize results via LLM
            if self._llm:
                synthesized = await self._llm.synthesize_response(results, message)
                if synthesized:
                    return synthesized

            # Fallback: manual summary
            lines = [f"**{intent.replace('_', ' ').title()} — Complete**\n"]
            for r in results:
                icon = "✅" if r["success"] else "❌"
                lines.append(f"{icon} **Step {r['step']}:** {r['description'][:80]}")
                if r["summary"]:
                    lines.append(f"   _{r['summary'][:200]}_")
            return "\n".join(lines)

        except Exception as e:
            return f"Error during multi-step execution: {e}"

    # ------------------------------------------------------------------
    # Phase 4: Memory query
    # ------------------------------------------------------------------

    async def _handle_query_memory(
        self,
        params: Dict[str, Any],
        organization_id: Optional[int] = None,
    ) -> str:
        """Search past findings via MemoryManager scoped by organization."""
        from app.dependencies import get_memory_manager

        target = params.get("target", "")
        if not target:
            return "What would you like me to search for?"
        if organization_id is None:
            return "Organization context is required to search memory."

        try:
            manager = await get_memory_manager()
            from app.memory.base.types import SearchStrategy
            from app.memory.base.models import MemorySearchQuery

            query = MemorySearchQuery(
                query_text=target,
                organization_id=str(organization_id),
                limit=5,
                strategy=SearchStrategy.HYBRID,
            )
            result = await manager.search_memory(query)

            if not result.records:
                return f"I couldn't find anything about '{target}' in my memory."

            lines = [f"**Found {len(result.records)} results for '{target}':**\n"]
            for r in result.records:
                m = r.metadata
                conf = f"{m.confidence:.0%}" if hasattr(m.confidence, "__round__") else m.confidence
                lines.append(f"- **{m.title}** (type: {m.memory_type.value}, confidence: {conf})")
                if r.content and r.content.summary:
                    lines.append(f"  {r.content.summary[:200]}")
            return "\n".join(lines)

        except Exception as e:
            return f"Error searching memory: {e}"

    # ------------------------------------------------------------------
    # Phase 4: Proactive follow-up suggestions
    # ------------------------------------------------------------------

    async def _suggest_followup(self, intent: str, response: str, message: str) -> Optional[str]:
        """Suggest a relevant follow-up action based on intent and results."""
        # Rule-based suggestions (deterministic)
        suggestion_map = {
            "investigate_ip": "Would you like me to run a vulnerability scan on this IP?",
            "scan_ip": "Should I check these findings against threat intelligence databases?",
            "check_hash": "Do you want me to search for related indicators in memory?",
            "status": "I can deploy additional services if needed — just ask!",
            "list_agents": "Want me to check the health of any specific agent?",
            "list_findings": "Would you like me to investigate any of these findings further?",
        }

        rule_suggestion = suggestion_map.get(intent)
        if rule_suggestion:
            return rule_suggestion

        # LLM-powered suggestion for complex intents
        if self._llm and intent in ("secure_network", "deploy_full", "phishing_campaign"):
            try:
                suggestion = await self._llm.suggest_followup(
                    [{"intent": intent, "response_preview": response[:300]}],
                    message,
                )
                return suggestion
            except Exception:
                pass

        return None

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    async def health_check(self) -> "AgentHealthReport":
        from app.agents.base.models import AgentHealthReport
        from datetime import datetime, timezone
        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self._runtime.status,
            checks={"intent_patterns": bool(_INTENT_PATTERNS)},
            message="ChatOrchestratorAgent operational",
            checked_at=datetime.now(timezone.utc),
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _response(
        self,
        text: str,
        context: Optional[AgentExecutionContext] = None,
    ) -> AgentExecutionResult:
        ctx = context or AgentExecutionContext(
            task_id=uuid4(),
            capability=AgentCapability.ORCHESTRATION,
            payload={},
            organization_id=0,
            user_id=0,
            correlation_id=str(uuid4()),
        )
        return self._build_result(
            context=ctx,
            status=ExecutionStatus.SUCCESS,
            output={"response": text, "intent": "direct"},
        )
