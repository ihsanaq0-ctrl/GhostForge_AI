"""Learning/Outcome Learning dependency providers (Phase 3)."""

from app.core.config import settings
from app.services.learning import FeedbackService, InMemoryExperienceStore
from app.services.learning_store import AbstractExperienceStore, PostgreSQLExperienceStore


_experience_store: AbstractExperienceStore = None
_feedback_service = None


async def get_experience_store() -> AbstractExperienceStore:
    """Get experience store singleton instance — in-memory or PostgreSQL.

    Backend selected via EXPERIENCE_STORE_BACKEND env var.
    Defaults to in-memory (dev/test).

    Returns:
        Experience store instance
    """
    global _experience_store

    if _experience_store is None:
        if settings.EXPERIENCE_STORE_BACKEND == "postgresql":
            _experience_store = PostgreSQLExperienceStore()
        else:
            _experience_store = InMemoryExperienceStore()

    return _experience_store


async def get_feedback_service() -> "FeedbackService":
    """Get feedback service singleton instance.

    Returns:
        FeedbackService instance
    """
    global _feedback_service

    if _feedback_service is None:
        store = await get_experience_store()
        from app.services.learning import FeedbackService
        _feedback_service = FeedbackService(store=store)

    return _feedback_service
