# GhostForge AI — NucleiTool
#
# Vulnerability scanner using ProjectDiscovery Nuclei.
# Actions: scan_target, scan_template, list_templates

import json
import re
from typing import Any, ClassVar, Dict, List

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType
from app.tools.local.base import LocalTool, _validate_hostname


class NucleiTool(LocalTool):
    """Nuclei vulnerability scanner — template-based security scanning."""

    TOOL_TYPE = ToolType.SCANNER
    SUPPORTED_ACTIONS: ClassVar[List[str]] = ["scan_target", "scan_template", "list_templates"]
    TOOL_VERSION = "1.0.0"
    EXECUTABLE_NAME = "nuclei"

    def __init__(self) -> None:
        metadata = ToolMetadata(
            name="nuclei",
            description="Nuclei — template-based vulnerability scanner",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["scanner", "vulnerability", "local"],
        )
        super().__init__(metadata)

    def _build_command(self, action: str, params: Dict[str, Any]) -> List[str]:
        target = params.get("target", params.get("ip", params.get("url", "")))
        if not target:
            raise ValueError("No target specified")

        # Validate target
        _validate_hostname(target, "target")

        # Ensure URL-like targets have a scheme
        if not target.startswith("http"):
            target = f"https://{target}"

        cmd = [self._executable_path, "-json"]

        if action == "scan_target":
            severity = str(params.get("severity", "medium,high,critical")).strip().lower()
            allowed_sev = {"info", "low", "medium", "high", "critical"}
            sev_parts = [s.strip() for s in severity.split(",") if s.strip()]
            if not sev_parts or any(s not in allowed_sev for s in sev_parts):
                raise ValueError(f"Invalid severity filter: {severity}")
            cmd.extend(["-u", target, "-severity", ",".join(sev_parts)])
        elif action == "scan_template":
            template = str(params.get("template", "")).strip()
            if (
                not template
                or template.startswith("-")
                or template.startswith("/")
                or template.startswith("\\")
                or ".." in template
                or not re.match(r"^[a-zA-Z0-9_./\-]+$", template)
            ):
                raise ValueError(f"Invalid template identifier: {template}")
            cmd.extend(["-u", target, "-t", template])
        elif action == "list_templates":
            cmd = [self._executable_path, "-tl"]
        else:
            cmd.extend(["-u", target])

        return cmd

    async def _parse_output(self, action: str, stdout: str, stderr: str, returncode: int) -> Dict[str, Any]:
        result = {
            "action": action,
            "findings": [],
            "total_findings": 0,
            "summary": "",
        }

        if returncode not in (0, 1):  # nuclei exits 1 on findings
            result["error"] = stderr[:500]
            return result

        for line in stdout.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                finding = json.loads(line)
                result["findings"].append({
                    "template_id": finding.get("template-id", ""),
                    "name": finding.get("info", {}).get("name", ""),
                    "severity": finding.get("info", {}).get("severity", ""),
                    "description": finding.get("info", {}).get("description", ""),
                    "matched_at": finding.get("matched-at", ""),
                    "type": finding.get("type", ""),
                    "host": finding.get("host", ""),
                })
            except json.JSONDecodeError:
                continue

        result["total_findings"] = len(result["findings"])
        by_severity = {}
        for f in result["findings"]:
            sev = f["severity"]
            by_severity[sev] = by_severity.get(sev, 0) + 1
        sev_str = ", ".join(f"{v} {k}" for k, v in sorted(by_severity.items()))
        result["summary"] = f"Found {result['total_findings']} vulnerabilities ({sev_str})" if sev_str else "No findings"
        return result
