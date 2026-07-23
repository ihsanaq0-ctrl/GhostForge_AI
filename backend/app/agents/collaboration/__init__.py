"""Agent collaboration module — multi-agent workflows and handoff patterns."""

from app.agents.collaboration.models import AgentHandoff, AgentResult, CollaborativeTask, CollaborationStrategy
from app.agents.collaboration.pipeline import CollaborationPipeline

__all__ = [
    "AgentHandoff",
    "AgentResult",
    "CollaborativeTask",
    "CollaborationStrategy",
    "CollaborationPipeline",
]
