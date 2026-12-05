"""State builder: Convert agent context to normalized state vector."""

import numpy as np
from typing import Dict, List
from app.agents.base.models import AgentExecutionContext
from app.agents.learning.schemas import AgentState


class StateBuilder:
    """Converts AgentExecutionContext to normalized state vector."""

    # Feature normalization bounds
    SEVERITY_MAX = 5
    CONFIDENCE_MAX = 1.0
    TIME_MINUTES_MAX = 1440  # 24 hours
    QUEUE_DEPTH_MAX = 100

    def build_state(self, context: AgentExecutionContext) -> AgentState:
        """Build state object from execution context."""
        payload = context.payload if isinstance(context.payload, dict) else {}
        meta = context.metadata if isinstance(context.metadata, dict) else {}
        raw_inputs = getattr(context, "inputs", None)
        inputs = raw_inputs if isinstance(raw_inputs, dict) else (
            payload.get("inputs") if isinstance(payload.get("inputs"), dict) else payload
        )

        # Extract alert/incident info
        alert_data = inputs.get("alert_data", {})
        severity = min(5, max(1, alert_data.get("severity_level", 3)))
        alert_type = alert_data.get("alert_type", "unknown")
        confidence = min(1.0, max(0.0, alert_data.get("confidence_score", 0.5)))

        # Extract memory context (similar incidents)
        similar_alerts = inputs.get("similar_alerts_count", 0)
        avg_resolution = inputs.get("avg_resolution_time_minutes", 30.0)
        success_rate = min(1.0, max(0.0, inputs.get("success_rate", 0.5)))

        # Extract available tools
        available_tools = inputs.get("available_tools", [])
        tool_success_rates = inputs.get("tool_success_rates", {})

        # Extract resource context
        queue_depth = inputs.get("agent_queue_depth", 0)
        resource_available = min(1.0, max(0.0, inputs.get("system_resource_available", 1.0)))

        # Extract RBAC context (attribute -> metadata -> payload -> safe defaults)
        analyst_role = (
            getattr(context, "analyst_role", None)
            or meta.get("analyst_role")
            or payload.get("analyst_role")
            or "analyst"
        )
        can_approve_high_risk = bool(
            getattr(context, "can_approve_high_risk", None)
            if getattr(context, "can_approve_high_risk", None) is not None
            else meta.get("can_approve_high_risk", payload.get("can_approve_high_risk", False))
        )
        allowed_tools = list(
            getattr(context, "allowed_tools", None)
            if getattr(context, "allowed_tools", None) is not None
            else meta.get("allowed_tools", payload.get("allowed_tools", []))
        )
        approved_targets = list(
            getattr(context, "approved_targets", None)
            if getattr(context, "approved_targets", None) is not None
            else meta.get("approved_targets", payload.get("approved_targets", []))
        )

        # Extract time context
        time_of_day = inputs.get("time_of_day", "business_hours")
        day_of_week = inputs.get("day_of_week", "weekday")
        incident_age = inputs.get("incident_age_hours", 0.0)

        return AgentState(
            severity_level=severity,
            alert_type=alert_type,
            confidence_score=confidence,
            similar_alerts_count=similar_alerts,
            avg_resolution_time_minutes=avg_resolution,
            success_rate=success_rate,
            available_tools=available_tools,
            tool_success_rates=tool_success_rates,
            agent_queue_depth=queue_depth,
            system_resource_available=resource_available,
            analyst_role=analyst_role,
            can_approve_high_risk=can_approve_high_risk,
            allowed_tool_list=allowed_tools,
            target_scope_approved=approved_targets,
            time_of_day=time_of_day,
            day_of_week=day_of_week,
            incident_age_hours=incident_age,
        )

    def to_vector(self, state: AgentState) -> np.ndarray:
        """
        Convert AgentState to normalized feature vector.
        Output: 64-dimensional normalized vector
        """

        features = []

        # 1. Severity (1 feature, normalized)
        features.append(state.severity_level / self.SEVERITY_MAX)

        # 2. Confidence (1 feature, already 0-1)
        features.append(state.confidence_score)

        # 3. Similar alerts (1 feature, log scale)
        features.append(np.log1p(state.similar_alerts_count) / 5.0)

        # 4. Avg resolution time (1 feature, normalized)
        features.append(min(1.0, state.avg_resolution_time_minutes / self.TIME_MINUTES_MAX))

        # 5. Success rate (1 feature, already 0-1)
        features.append(state.success_rate)

        # 6. Queue depth (1 feature, normalized)
        features.append(min(1.0, state.agent_queue_depth / self.QUEUE_DEPTH_MAX))

        # 7. Resource available (1 feature, already 0-1)
        features.append(state.system_resource_available)

        # 8. Incident age (1 feature, log scale)
        features.append(np.log1p(state.incident_age_hours) / 10.0)

        # 9-12. Time features (one-hot: business_hours, after_hours, weekday, weekend)
        features.append(1.0 if state.time_of_day == "business_hours" else 0.0)
        features.append(1.0 if state.time_of_day == "after_hours" else 0.0)
        features.append(1.0 if state.day_of_week == "weekday" else 0.0)
        features.append(1.0 if state.day_of_week == "weekend" else 0.0)

        # 13. RBAC features (1 feature: can approve high risk)
        features.append(1.0 if state.can_approve_high_risk else 0.0)

        # 14-23. Tool availability (top 10 tools, one-hot)
        top_tools = ["nmap", "wazuh_query", "velociraptor", "nuclei", "sigma",
                     "threat_intel", "enrichment", "memory_query", "escalate", "report"]
        for tool in top_tools:
            features.append(1.0 if tool in state.available_tools else 0.0)

        # 24-33. Tool success rates (top 10 tools)
        for tool in top_tools:
            success_rate = state.tool_success_rates.get(tool, 0.5)
            features.append(min(1.0, max(0.0, success_rate)))

        # 34-38. Alert type one-hot encoding (top 5 types)
        alert_types = ["network", "endpoint", "application", "security", "other"]
        for atype in alert_types:
            features.append(1.0 if state.alert_type == atype else 0.0)

        # 39-43. Role encoding (5 types)
        roles = ["analyst", "lead", "admin", "soc_operator", "other"]
        for role in roles:
            features.append(1.0 if state.analyst_role == role else 0.0)

        # 44-53. Approved targets (top 10, one-hot)
        approved_targets = ["internal_network", "test_env", "dmz", "cloud", "endpoint",
                           "database", "api_gateway", "web_server", "file_server", "other"]
        for target in approved_targets:
            features.append(1.0 if target in state.target_scope_approved else 0.0)

        # 54-63. Padding for future expansion
        features.extend([0.0] * 10)

        return np.array(features, dtype=np.float32)
