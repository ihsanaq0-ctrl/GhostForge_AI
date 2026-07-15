"""Resilience patterns for GhostForge AI.

Provides pre-configured retry decorators for database, external
integrations, and orchestration operations using tenacity.
"""

import logging
from typing import Type, Tuple

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_log,
    after_log,
)

logger = logging.getLogger(__name__)


# ---------- helpers ----------

def _before_retry(retry_state) -> None:
    logger.warning(
        "Retrying operation",
        extra={
            "attempt": retry_state.attempt_number,
            "fn": retry_state.fn.__name__ if retry_state.fn else "unknown",
            "wait": retry_state.next_action.sleep if retry_state.next_action else 0,
        },
    )


def _after_retry(retry_state) -> None:
    if retry_state.outcome and not retry_state.outcome.failed:
        logger.info(
            "Operation succeeded after retries",
            extra={"attempts": retry_state.attempt_number},
        )


# ---------- retry decorators ----------

# Database operations: transient connection / pool errors
db_retry = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(
        (ConnectionError, TimeoutError, OSError)
    ),
    before_sleep=_before_retry,
    after=_after_retry,
    reraise=True,
)

# External API calls (integrations, HTTP clients)
external_api_retry = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    retry=retry_if_exception_type(
        (ConnectionError, TimeoutError, OSError)
    ),
    before_sleep=_before_retry,
    after=_after_retry,
    reraise=True,
)

# Generic transient-error retry (configurable for ad-hoc use)
def transient_retry(
    attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 30.0,
    retry_on: Tuple[Type[Exception], ...] = (Exception,),
):
    """Build a retry decorator for custom use cases."""
    return retry(
        stop=stop_after_attempt(attempts),
        wait=wait_exponential(multiplier=2, min=min_wait, max=max_wait),
        retry=retry_if_exception_type(retry_on),
        before_sleep=_before_retry,
        after=_after_retry,
        reraise=True,
    )
