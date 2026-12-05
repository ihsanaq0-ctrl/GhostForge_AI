"""Lightweight background scheduler for nightly and periodic tasks.

Uses asyncio — no external dependency like APScheduler or Celery needed.
Tasks run in the event loop as background coroutines.

Currently scheduled:
- Nightly training (RL policy network) at 2:00 AM local
"""

import asyncio
import logging
from datetime import datetime, time, timedelta
from typing import Optional

from app.db.session import AsyncSessionLocal

logger = logging.getLogger("ghostforge.scheduler")

# Active background task reference (for cancellation on shutdown)
_scheduler_task: Optional[asyncio.Task] = None


async def start_scheduler() -> None:
    """Start the background scheduler.

    Called during application startup. Creates a single long-lived task
    that runs periodic checks and dispatches scheduled jobs.
    """
    global _scheduler_task
    if _scheduler_task is not None:
        logger.warning("Scheduler already running")
        return

    _scheduler_task = asyncio.create_task(_scheduler_loop())
    logger.info("Background scheduler started")


async def stop_scheduler() -> None:
    """Stop the background scheduler.

    Called during application shutdown. Cancels the scheduler loop.
    """
    global _scheduler_task
    if _scheduler_task is None:
        return

    _scheduler_task.cancel()
    try:
        await _scheduler_task
    except asyncio.CancelledError:
        pass
    _scheduler_task = None
    logger.info("Background scheduler stopped")


async def _scheduler_loop() -> None:
    """Main scheduler loop.

    Checks every 60 seconds whether a scheduled job should fire.
    Currently handles:
    - Nightly training at 02:00
    """
    last_training_date = None

    while True:
        try:
            now = datetime.now()

            # Nightly training: fire once per day after 02:00
            if now.hour >= 2 and (last_training_date is None or last_training_date < now.date()):
                logger.info("Scheduler: nightly training trigger fired")
                try:
                    await _run_nightly_training()
                except Exception as e:
                    logger.error(f"Nightly training failed: {e}")
                last_training_date = now.date()

            await asyncio.sleep(60)

        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Scheduler loop error: {e}")
            await asyncio.sleep(60)


async def _run_nightly_training() -> None:
    """Run the RL training pipeline for all registered agents.

    Loads agents from the database and runs training for each one.
    """
    from app.agents.learning.training_pipeline import OfflineLearningPipeline
    from app.models import BaseModel

    pipeline = OfflineLearningPipeline()

    async with AsyncSessionLocal() as session:
        from sqlalchemy import select
        from app.models.rl_experience import RlExperience

        # Get distinct agent IDs that have experiences
        result = await session.execute(
            select(RlExperience.agent_id).distinct()
        )
        agent_ids = [row[0] for row in result.all()]

        if not agent_ids:
            logger.info("Nightly training: no agents with experiences found")
            return

        logger.info(f"Nightly training: found {len(agent_ids)} agent(s) with experiences")

        for agent_id_str in agent_ids:
            try:
                # Build a minimal agent model-like object for the pipeline
                agent_model = type("AgentModel", (), {
                    "id": agent_id_str,
                    "policy_version": 0,
                    "policy_weights": None,
                    "last_training_at": None,
                })()

                from uuid import UUID
                parsed_agent_id = UUID(str(agent_id_str))
                update = await pipeline.train_agent_policy(
                    parsed_agent_id, session, type("AgentModel", (), {"id": agent_id_str})
                )
                if update:
                    logger.info(f"Agent {agent_id_str} trained to v{update.new_version}")
                else:
                    logger.info(f"Agent {agent_id_str}: training skipped (insufficient data or error)")
            except Exception as e:
                logger.error(f"Nightly training failed for agent {agent_id_str}: {e}")
