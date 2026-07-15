"""Shared rate limiter instance for GhostForge AI.

Extracted so both main.py and endpoint files can import the same instance
for @limiter.limit(...) decorators.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

# Single shared limiter — default 60/min global fallback
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["60/minute"],
)
