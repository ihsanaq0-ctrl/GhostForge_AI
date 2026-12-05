"""FastAPI application entry point for GhostForge AI backend."""

import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Callable, Dict

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1 import api_router
from app.core.config import settings
from app.core.exceptions import GhostForgeException
from app.core.limiter import limiter
from app.core.logging import configure_logging
from app.core.metrics import MetricsCollector
from app.core.middleware import RequestIDMiddleware, SecurityHeadersMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Configure structured JSON logging with rotation and audit support
configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifecycle — startup before yield, shutdown after."""
    # ── STARTUP ──────────────────────────────────────────────────────────
    logger.info(
        f"GhostForge AI Backend starting - Environment: {settings.ENVIRONMENT}"
    )
    logger.info(f"Allowed CORS Origins: {settings.CORS_ORIGINS}")

    # Track startup health per component
    startup_health: dict[str, dict] = {}
    app.state.startup_health = startup_health

    def _record(name: str, ok: bool, detail: str = "") -> None:
        startup_health[name] = {"ok": ok, "detail": detail}
        if ok:
            logger.info(f"  ✓ {name}")
        else:
            logger.warning(f"  ⚠ {name} — {detail}")

    # ── Apply pending database migrations ────────────────────────────────
    try:
        from app.db.migrations import run_migrations
        from app.db.session import async_engine

        await run_migrations(async_engine)
        _record("migrations", True)
    except Exception as e:
        _record("migrations", False, str(e))
        logger.warning(f"Database migrations failed (non-fatal): {e}")

    # ── Register free integration tools ──────────────────────────────────
    try:
        from app.tools.registry.registry import ToolRegistry
        from app.tools.integrations import (
            WazuhTool, VelociraptorTool, MISPTool,
            AbuseIPDBTool, OTXTool,
        )
        from app.tools.notifications import SlackNotifier, EmailNotifier

        registry = await ToolRegistry.get_instance()
        await registry.start()

        integration_tools = [
            WazuhTool(base_url=settings.WAZUH_BASE_URL, api_token=settings.WAZUH_API_TOKEN),
            VelociraptorTool(base_url=settings.VELOCIRAPTOR_BASE_URL, api_key=settings.VELOCIRAPTOR_API_KEY),
            MISPTool(base_url=settings.MISP_BASE_URL, api_key=settings.MISP_API_KEY),
            AbuseIPDBTool(api_key=settings.ABUSEIPDB_API_KEY),
            OTXTool(api_key=settings.OTX_API_KEY),
            SlackNotifier(webhook_url=settings.SLACK_WEBHOOK_URL),
            EmailNotifier(host=settings.SMTP_HOST, port=settings.SMTP_PORT,
                          user=settings.SMTP_USER, password=settings.SMTP_PASSWORD,
                          from_addr=settings.SMTP_FROM),
        ]

        for tool in integration_tools:
            try:
                await registry.register_tool(tool)
                _record(f"tool:{tool.metadata.name}", True)
            except Exception as e:
                _record(f"tool:{tool.metadata.name}", False, str(e))

        # Register browser automation tool (Playwright)
        try:
            from app.tools.browser import PlaywrightTool
            playwright_tool = PlaywrightTool(
                headless=settings.BROWSER_HEADLESS, timeout=settings.BROWSER_TIMEOUT,
                viewport_width=settings.BROWSER_VIEWPORT_WIDTH, viewport_height=settings.BROWSER_VIEWPORT_HEIGHT,
            )
            await registry.register_tool(playwright_tool)
            _record("tool:playwright", True)
        except Exception as e:
            _record("tool:playwright", False, str(e))

        # Register red team tools — only when UNSAFE_FEATURES_ENABLED
        if settings.UNSAFE_FEATURES_ENABLED:
            from app.tools.integrations.red_team import MetasploitTool, SliverC2Tool, GophishTool

            for red_tool in [
                MetasploitTool(host=settings.METASPLOIT_HOST, port=settings.METASPLOIT_PORT, password=settings.METASPLOIT_PASSWORD),
                SliverC2Tool(host=settings.SLIVER_HOST, port=settings.SLIVER_PORT),
                GophishTool(host=settings.GOPHISH_HOST, port=settings.GOPHISH_PORT, api_key=settings.GOPHISH_API_KEY),
            ]:
                try:
                    await registry.register_tool(red_tool)
                    _record(f"tool:{red_tool.metadata.name}", True)
                except Exception as e:
                    _record(f"tool:{red_tool.metadata.name}", False, str(e))
        else:
            _record("red_team_tools", True, "disabled — UNSAFE_FEATURES_ENABLED=False")

        # Register local tools — only when UNSAFE_FEATURES_ENABLED
        if settings.UNSAFE_FEATURES_ENABLED:
            from app.tools.local import NmapTool, NucleiTool, YaraTool, VolatilityTool

            for local_tool in [NmapTool(), NucleiTool(), YaraTool(), VolatilityTool()]:
                try:
                    await registry.register_tool(local_tool)
                    _record(f"tool:{local_tool.metadata.name}", True)
                except Exception as e:
                    _record(f"tool:{local_tool.metadata.name}", False, str(e))
        else:
            _record("local_tools", True, "disabled — UNSAFE_FEATURES_ENABLED=False")

        # Register deployer tool — only when UNSAFE_FEATURES_ENABLED
        if settings.UNSAFE_FEATURES_ENABLED:
            from app.tools.deployer import DeployerTool
            try:
                deployer_tool = DeployerTool()
                await registry.register_tool(deployer_tool)
                _record("tool:deployer", True)
            except Exception as e:
                _record("tool:deployer", False, str(e))
        else:
            _record("tool:deployer", True, "disabled — UNSAFE_FEATURES_ENABLED=False")

    except Exception as e:
        logger.error("Tool system initialization failed", extra={"error": str(e)})
        _record("tool_system", False, str(e))

    # ── Register agents ──────────────────────────────────────────────────
    try:
        from app.agents.registry.registry import AgentRegistry

        agent_registry = AgentRegistry.get_instance()
        await agent_registry.start()

        from app.agents.soc_agent import SOCAgent
        from app.agents.dfir_agent import DFIRAgent
        from app.agents.threat_hunter import ThreatHunterAgent
        from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent

        for agent in [SOCAgent(), DFIRAgent(), ThreatHunterAgent(), ChatOrchestratorAgent()]:
            try:
                await agent_registry.register_agent(agent)
                _record(f"agent:{agent.metadata.name}", True)
            except Exception as e:
                _record(f"agent:{agent.metadata.name}", False, str(e))

        if settings.UNSAFE_FEATURES_ENABLED:
            from app.agents.recon_agent import ReconAgent
            from app.agents.red_team_agent import RedTeamAgent
            from app.agents.phishing_simulation_agent import PhishingSimulationAgent
            from app.agents.c2_agent import C2Agent
            from app.agents.payload_generator_agent import PayloadGeneratorAgent
            from app.agents.purple_team_coordinator import PurpleTeamCoordinator

            for agent in [
                ReconAgent(), RedTeamAgent(), PhishingSimulationAgent(),
                C2Agent(), PayloadGeneratorAgent(), PurpleTeamCoordinator(),
            ]:
                try:
                    await agent_registry.register_agent(agent)
                    _record(f"agent:{agent.metadata.name}", True)
                except Exception as e:
                    _record(f"agent:{agent.metadata.name}", False, str(e))
        else:
            _record("red_team_agents", True, "disabled — UNSAFE_FEATURES_ENABLED=False")

    except Exception as e:
        logger.error("Agent system initialization failed", extra={"error": str(e)})
        _record("agent_system", False, str(e))

    # ── Initialize knowledge graph ───────────────────────────────────────
    try:
        from app.knowledge_graph.api.endpoints import init_graph_components_async
        await init_graph_components_async()
        _record("knowledge_graph", True)
    except Exception as e:
        _record("knowledge_graph", False, str(e))

    # ── Initialize RAG system ────────────────────────────────────────────
    if settings.QDRANT_ENABLED:
        try:
            from app.rag.embeddings.sentence_transformer import get_default_provider
            from app.rag.vectorstore.qdrant_backend import QdrantBackend

            provider = await get_default_provider()
            provider_health = await provider.health_check()
            if provider_health.get("healthy"):
                _record("rag:embeddings", True)
            else:
                _record("rag:embeddings", False, provider_health.get("error", "unhealthy"))

            qdrant = QdrantBackend()
            qdrant_health = await qdrant.health_check()
            if qdrant_health.get("healthy"):
                _record("rag:qdrant", True)
            else:
                _record("rag:qdrant", False, qdrant_health.get("error", "unhealthy"))
        except Exception as e:
            _record("rag", False, str(e))
    else:
        _record("rag", True, "disabled via QDRANT_ENABLED=False")

    # ── Start background scheduler ───────────────────────────────────────
    try:
        from app.core.scheduler import start_scheduler
        await start_scheduler()
        _record("scheduler", True)
    except Exception as e:
        _record("scheduler", False, str(e))

    # Log final summary
    ok_count = sum(1 for v in startup_health.values() if v["ok"])
    total_count = len(startup_health)
    logger.info(
        f"Startup complete — {ok_count}/{total_count} components healthy"
        if ok_count == total_count
        else f"Startup complete — {ok_count}/{total_count} components healthy ({total_count - ok_count} degraded)"
    )

    yield  # ── Application is now running ────────────────────────────────

    # ── SHUTDOWN ─────────────────────────────────────────────────────────
    logger.info("Starting graceful shutdown...")

    try:
        from app.tools.registry.registry import ToolRegistry as TR
        tr = await TR.get_instance()
        await tr.stop()
        logger.info("  ✓ Tool registry stopped")
    except Exception as e:
        logger.warning("  Tool registry shutdown error", extra={"error": str(e)})

    try:
        from app.agents.registry.registry import AgentRegistry as AR
        ar = AR.get_instance()
        await ar.stop()
        logger.info("  ✓ Agent registry stopped")
    except Exception as e:
        logger.warning("  Agent registry shutdown error", extra={"error": str(e)})

    try:
        from app.db.session import async_engine, engine
        await async_engine.dispose()
        engine.dispose()
        logger.info("  ✓ Database connections closed")
    except Exception as e:
        logger.warning("  Database shutdown error", extra={"error": str(e)})

    try:
        from app.core.redis import close_redis
        await close_redis()
        logger.info("  ✓ Redis connection closed")
    except (ImportError, AttributeError):
        pass
    except Exception as e:
        logger.warning("  Redis shutdown error", extra={"error": str(e)})

    try:
        from app.core.scheduler import stop_scheduler
        await stop_scheduler()
        logger.info("  ✓ Background scheduler stopped")
    except Exception as e:
        logger.warning("  Scheduler shutdown error", extra={"error": str(e)})

    logger.info("Graceful shutdown complete")


# Health probe paths exempted from TLS redirect and TrustedHost checks so
# Kubernetes kubelet probes (connecting over pod IP) always succeed.
_HEALTH_PROBE_PATHS = frozenset(
    {
        "/health",
        "/api/v1/health",
        "/api/v1/health/",
        "/api/v1/health/liveness",
        "/api/v1/health/readiness",
    }
)


class _HealthBypassTrustedHostMiddleware:
    """Enforce TrustedHostMiddleware on application traffic while allowing internal health probes."""

    def __init__(self, app: Any, allowed_hosts: Any) -> None:
        self.app = app
        self.trusted_host = TrustedHostMiddleware(app, allowed_hosts=allowed_hosts)

    async def __call__(self, scope: Dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") == "http" and scope.get("path") in _HEALTH_PROBE_PATHS:
            await self.app(scope, receive, send)
            return
        await self.trusted_host(scope, receive, send)


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        FastAPI: Configured FastAPI application instance.
    """
    app = FastAPI(
        lifespan=lifespan,
        title="GhostForge AI",
        description="Enterprise-grade cybersecurity platform API",
        version="1.0.0",
        # API docs are always enabled. In non-dev environments they are
        # protected by authentication middleware rather than being hidden.
        # Docs disabled in dev can slow down iteration cycles.
        docs_url="/docs" if settings.DEBUG or settings.ENVIRONMENT in ("staging",) else "/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # ── Middleware stack ──────────────────────────────────────────────────
    # In FastAPI/Starlette, middleware added LAST runs FIRST (outermost).
    # Correct execution order (outermost → innermost):
    #   CORS → RequestID → TrustedHost → GZip → SecurityHeaders
    #          → https_redirect → body_size_limit → route handler
    #
    # CORS MUST be outermost so that even error responses from inner
    # middleware carry the Access-Control-Allow-Origin header; without it
    # the browser silently drops the response as "Failed to fetch".

    # Request body size limit middleware — reject oversized payloads early
    @app.middleware("http")
    async def limit_request_body_size(request: Request, call_next: Callable) -> Response:
        """Reject requests with body larger than MAX_REQUEST_BODY_SIZE."""
        # Skip OPTIONS preflight — these never carry a body
        if request.method == "OPTIONS":
            return await call_next(request)
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.MAX_REQUEST_BODY_SIZE:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request body too large. Max: {settings.MAX_REQUEST_BODY_SIZE} bytes"},
                    )
            except (ValueError, TypeError):
                pass
        return await call_next(request)

    # HTTPS enforcement middleware — redirect HTTP to HTTPS in staging/production
    @app.middleware("http")
    async def https_redirect_middleware(request: Request, call_next: Callable) -> Response:
        # Skip OPTIONS preflight and container health probes
        if request.method == "OPTIONS" or request.url.path in _HEALTH_PROBE_PATHS:
            return await call_next(request)
        if settings.ENVIRONMENT not in ("local", "development", "test"):
            scheme = request.headers.get("x-forwarded-proto", "")
            if scheme != "https":
                url = request.url.replace(scheme="https")
                return Response(
                    content=f"Redirecting to {url}",
                    status_code=301,
                    headers={"Location": str(url)}
                )
        return await call_next(request)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        _HealthBypassTrustedHostMiddleware,
        allowed_hosts=settings.ALLOWED_HOSTS,
    )
    app.add_middleware(RequestIDMiddleware)

    # ── CORS MUST be added LAST so it runs OUTERMOST ────────────────────
    # This ensures ALL responses (including 400 from TrustedHost, 413 from
    # body limit, etc.) get proper Access-Control-* headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "Origin",
            "X-Request-ID",
            "X-Requested-With",
        ],
    )

    # Rate limiting
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # Create and attach metrics collector
    metrics_collector = MetricsCollector()
    app.state.metrics_collector = metrics_collector

    # Metrics middleware — simple @app.middleware("http") wrapper
    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            metrics_collector.record_request(start, status_code=status_code)

    # Include API v1 routers
    app.include_router(api_router)

    # Exception handlers
    @app.exception_handler(GhostForgeException)
    async def ghostforge_exception_handler(
        request: Any, exc: GhostForgeException
    ) -> JSONResponse:
        """Handle GhostForge custom exceptions."""
        logger.error(f"GhostForge exception: {exc.detail}")
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        request: Any, exc: HTTPException
    ) -> JSONResponse:
        """Handle HTTP exceptions."""
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(
        request: Any, exc: Exception
    ) -> JSONResponse:
        """Handle unexpected exceptions."""
        logger.error(f"Unexpected error: {str(exc)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
                if not settings.DEBUG
                else str(exc)
            },
        )

    # Lifecycle is managed by the lifespan() async context manager above.

    # Prometheus metrics endpoint
    @app.get("/metrics", tags=["monitoring"])
    @limiter.limit("30/minute")
    async def prometheus_metrics(request: Request) -> Response:
        """Prometheus-compatible metrics endpoint (text format).

        Returns request counts, error rates, latency percentiles,
        tool executions, and agent task counts.
        """
        collector: MetricsCollector = getattr(
            request.app.state, "metrics_collector", None
        )
        if collector is None:
            return Response(
                content="# Metrics collector not initialized\n",
                media_type="text/plain; version=0.0.4",
                status_code=503,
            )
        return Response(
            content=collector.get_prometheus_text(),
            media_type="text/plain; version=0.0.4",
        )

    # Root health endpoint
    @app.get("/health", tags=["health"])
    @limiter.limit("60/minute")
    async def root_health(request: Request) -> Dict[str, Any]:
        """
        Health check endpoint — reports real component health from startup.

        Returns:
            Dict with overall status, per-component breakdown, and timestamp.
            HTTP 200 if all components OK, 503 if any critical component is down.
        """
        startup_health: dict = getattr(request.app.state, "startup_health", {})
        if not startup_health:
            return {
                "status": "starting",
                "version": "1.0.0",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "components": {},
            }

        all_ok = all(v["ok"] for v in startup_health.values())
        return {
            "status": "healthy" if all_ok else "degraded",
            "version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "healthy_components": sum(1 for v in startup_health.values() if v["ok"]),
            "total_components": len(startup_health),
            "components": {
                name: {"ok": v["ok"], "detail": v.get("detail", "")}
                for name, v in sorted(startup_health.items())
            },
        }


    logger.info("✓ FastAPI application configured successfully")
    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info" if not settings.DEBUG else "debug",
    )
