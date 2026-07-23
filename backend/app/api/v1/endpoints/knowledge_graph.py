"""V1 API endpoint wrapper for knowledge graph routes.

Re-exports the router from the knowledge_graph module so it
registers under the standard V1 prefix.
"""

from app.knowledge_graph.api.endpoints import router

__all__ = ["router"]
