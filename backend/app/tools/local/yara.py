# GhostForge AI — YaraTool
#
# Malware pattern matching using YARA.
# Actions: scan_file, scan_directory, scan_process

import re
from typing import Any, ClassVar, Dict, List

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType
from app.tools.local.base import LocalTool, _validate_file_path, _validate_pid


class YaraTool(LocalTool):
    """YARA — malware pattern matching and file scanning."""

    TOOL_TYPE = ToolType.DFIR
    SUPPORTED_ACTIONS: ClassVar[List[str]] = ["scan_file", "scan_directory", "scan_process"]
    TOOL_VERSION = "1.0.0"
    EXECUTABLE_NAME = "yara"

    def __init__(self) -> None:
        metadata = ToolMetadata(
            name="yara",
            description="YARA — pattern matching for malware identification and file classification",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["dfir", "malware", "scanning", "local"],
        )
        super().__init__(metadata)

    def _build_command(self, action: str, params: Dict[str, Any]) -> List[str]:
        rules = params.get("rules", params.get("rules_path", ""))
        if not rules:
            raise ValueError("No YARA rules specified")
        _validate_file_path(rules, "rules")

        cmd = [self._executable_path]

        if action == "scan_file":
            target = params.get("target", params.get("file", ""))
            if not target:
                raise ValueError("No target file specified")
            _validate_file_path(target, "target")
            cmd.extend([rules, target])

        elif action == "scan_directory":
            target = params.get("target", params.get("directory", ""))
            if not target:
                raise ValueError("No target directory specified")
            _validate_file_path(target, "directory")
            cmd.extend(["-r", rules, target])

        elif action == "scan_process":
            pid = str(params.get("pid", params.get("target", "")))
            if not pid:
                raise ValueError("No PID specified")
            _validate_pid(pid, "pid")
            cmd.extend([rules, str(pid)])

        else:
            raise ValueError(f"Unknown action: {action}")

        return cmd

    async def _parse_output(self, action: str, stdout: str, stderr: str, returncode: int) -> Dict[str, Any]:
        result = {
            "action": action,
            "matches": [],
            "total_matches": 0,
            "summary": "",
        }

        if returncode not in (0, 1):  # yara exits 1 on matches
            result["error"] = stderr[:500]
            return result

        # YARA output format: rule_name file_path
        # One match per line
        for line in stdout.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) >= 2:
                result["matches"].append({
                    "rule": parts[0],
                    "target": parts[1],
                })
            elif len(parts) == 1:
                result["matches"].append({"rule": parts[0], "target": ""})

        result["total_matches"] = len(result["matches"])
        unique_rules = len(set(m["rule"] for m in result["matches"]))
        result["summary"] = f"{result['total_matches']} matches from {unique_rules} rules"
        return result
