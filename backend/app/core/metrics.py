"""Metrics collection for GhostForge AI backend.

Provides a MetricsCollector class that records request counts, error rates,
latency percentiles, tool executions, and agent task metrics.
Exposes a /metrics endpoint in Prometheus text format.
"""

import logging
import time
from typing import Callable

from fastapi import Request, Response

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Collects HTTP request metrics for the /metrics endpoint.

    Thread-safe for async use; all access is single-threaded within
    an ASGI event loop.
    """

    def __init__(self) -> None:
        self._request_count: int = 0
        self._error_count: int = 0
        self._status_counts: dict[int, int] = {}
        self._latencies: list[float] = []
        self._tool_executions: dict[str, int] = {}
        self._agent_tasks: dict[str, int] = {}
        self._start_time: float = time.time()

    def record_request(self, start: float, status_code: int = 200) -> None:
        """Record one completed request."""
        self._request_count += 1
        if status_code >= 500:
            self._error_count += 1
        self._status_counts[status_code] = self._status_counts.get(status_code, 0) + 1
        elapsed_ms = (time.perf_counter() - start) * 1000
        self._latencies.append(elapsed_ms)
        if len(self._latencies) > 1000:
            self._latencies = self._latencies[-1000:]

    def record_tool_execution(self, tool_name: str, success: bool) -> None:
        """Record a tool execution."""
        key = f"{tool_name}:{'success' if success else 'fail'}"
        self._tool_executions[key] = self._tool_executions.get(key, 0) + 1

    def record_agent_task(self, agent_name: str, success: bool) -> None:
        """Record an agent task execution."""
        key = f"{agent_name}:{'success' if success else 'fail'}"
        self._agent_tasks[key] = self._agent_tasks.get(key, 0) + 1

    def get_prometheus_text(self) -> str:
        """Return metrics in Prometheus text format (not JSON)."""
        lines: list[str] = []
        lines.append("# HELP ghostforge_http_requests_total Total HTTP requests")
        lines.append("# TYPE ghostforge_http_requests_total counter")
        for status, count in sorted(self._status_counts.items()):
            lines.append(f'ghostforge_http_requests_total{{status="{status}"}} {count}')
        if not self._status_counts:
            lines.append(f'ghostforge_http_requests_total{{status="200"}} {self._request_count}')

        lines.append("# HELP ghostforge_http_errors_total Total HTTP 5xx errors")
        lines.append("# TYPE ghostforge_http_errors_total counter")
        lines.append(f"ghostforge_http_errors_total {self._error_count}")

        latencies = self._latencies
        if latencies:
            avg_ms = sum(latencies) / len(latencies)
            p95 = sorted(latencies)[int(len(latencies) * 0.95)]
            lines.append("# HELP ghostforge_http_latency_ms HTTP request latency in ms")
            lines.append("# TYPE ghostforge_http_latency_ms gauge")
            lines.append(f"ghostforge_http_latency_ms{{quantile=\"avg\"}} {avg_ms:.2f}")
            lines.append(f"ghostforge_http_latency_ms{{quantile=\"p95\"}} {p95:.2f}")

        lines.append("# HELP ghostforge_tool_executions_total Tool execution count by tool and status")
        lines.append("# TYPE ghostforge_tool_executions_total counter")
        for key, count in sorted(self._tool_executions.items()):
            tool, status = key.rsplit(":", 1)
            lines.append(f'ghostforge_tool_executions_total{{tool="{tool}",status="{status}"}} {count}')

        lines.append("# HELP ghostforge_agent_tasks_total Agent task count by agent and status")
        lines.append("# TYPE ghostforge_agent_tasks_total counter")
        for key, count in sorted(self._agent_tasks.items()):
            agent, status = key.rsplit(":", 1)
            lines.append(f'ghostforge_agent_tasks_total{{agent="{agent}",status="{status}"}} {count}')

        lines.append("# HELP ghostforge_uptime_seconds Application uptime")
        lines.append("# TYPE ghostforge_uptime_seconds gauge")
        lines.append(f"ghostforge_uptime_seconds {time.time() - self._start_time:.0f}")

        lines.append("")
        return "\n".join(lines)

    def get_metrics(self) -> dict:
        """Return a snapshot as JSON (legacy, kept for compatibility)."""
        total = self._request_count
        errors = self._error_count
        latencies = self._latencies

        avg_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
        min_ms = round(min(latencies), 2) if latencies else 0.0
        max_ms = round(max(latencies), 2) if latencies else 0.0
        p95 = 0.0
        if len(latencies) >= 20:
            p95 = round(sorted(latencies)[int(len(latencies) * 0.95)], 2)

        return {
            "total_requests": total,
            "total_errors": errors,
            "error_rate": round(errors / total, 4) if total > 0 else 0.0,
            "latency_ms": {
                "avg": avg_ms, "min": min_ms, "max": max_ms, "p95": p95, "samples": len(latencies),
            },
            "tool_executions": self._tool_executions,
            "agent_tasks": self._agent_tasks,
            "uptime_seconds": time.time() - self._start_time,
        }


def track_memory_operation(operation: str):
    """Decorator for tracking memory manager operation metrics."""
    def decorator(func: Callable):
        async def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return await func(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - start
                if elapsed > 1.0:
                    logging.getLogger("ghostforge.metrics").warning(
                        "Slow memory operation",
                        extra={"operation": operation, "duration_s": round(elapsed, 3)},
                    )
        return wrapper
    return decorator
