"""V1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1.endpoints import health, status, auth, organizations, orchestration, alerts, cases, iocs, approvals, memory, learning, integrations, browser, agents, chat, audit_log, knowledge_graph, red_team, teams, projects, org_roles, admin_sessions, rules_of_engagement

# Create main API router for v1
api_router = APIRouter(prefix="/api/v1", tags=["v1"])

# Include endpoint routers
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(status.router, prefix="/status", tags=["status"])
api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(alerts.router, tags=["alerts"])
api_router.include_router(cases.router, tags=["cases"])
api_router.include_router(iocs.router, tags=["iocs"])
api_router.include_router(approvals.router, tags=["approvals"])
api_router.include_router(memory.router, tags=["memory"])
api_router.include_router(organizations.router, tags=["organizations"])
api_router.include_router(orchestration.router, prefix="/orchestration", tags=["orchestration"])
api_router.include_router(learning.router, prefix="/learning", tags=["learning"])
api_router.include_router(integrations.router, tags=["integrations"])
api_router.include_router(browser.router, tags=["browser"])
api_router.include_router(agents.router, tags=["agents"])
api_router.include_router(knowledge_graph.router, tags=["knowledge-graph"])
api_router.include_router(chat.router, tags=["chat"])
api_router.include_router(audit_log.router, tags=["audit"])
api_router.include_router(red_team.router, tags=["red-team"])
api_router.include_router(teams.router, tags=["teams"])
api_router.include_router(projects.router, tags=["projects"])
api_router.include_router(org_roles.router, tags=["organization-roles"])
api_router.include_router(admin_sessions.router, tags=["admin"])
api_router.include_router(rules_of_engagement.router, tags=["rules-of-engagement"])

__all__ = ["api_router"]
