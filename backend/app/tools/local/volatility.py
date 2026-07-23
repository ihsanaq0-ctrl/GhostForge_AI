# GhostForge AI — VolatilityTool
#
# Memory forensics using Volatility 3.
# Actions: image_info, list_processes, network_connections, scan_malware, dump_memory

import json
import re
from typing import Any, ClassVar, Dict, List

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType
from app.tools.local.base import LocalTool, _validate_file_path, _validate_pid


class VolatilityTool(LocalTool):
    """Volatility — memory forensics (Volatility 3 preferred)."""

    TOOL_TYPE = ToolType.DFIR
    SUPPORTED_ACTIONS: ClassVar[List[str]] = [
        "image_info", "list_processes", "network_connections",
        "scan_malware", "dump_memory",
    ]
    TOOL_VERSION = "1.0.0"
    EXECUTABLE_NAME = "vol"

    def __init__(self) -> None:
        metadata = ToolMetadata(
            name="volatility",
            description="Volatility — memory forensics framework for RAM dump analysis",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["dfir", "memory", "forensics", "local"],
        )
        super().__init__(metadata)

    def _build_command(self, action: str, params: Dict[str, Any]) -> List[str]:
        dump = params.get("dump", params.get("memory_dump", params.get("file", "")))
        if not dump:
            raise ValueError("No memory dump file specified")
        _validate_file_path(dump, "memory_dump")

        cmd = [self._executable_path, "-f", dump]

        if action == "image_info":
            cmd.append("windows.info")
        elif action == "list_processes":
            cmd.extend(["windows.pslist", "--output", "json"])
        elif action == "network_connections":
            cmd.extend(["windows.netscan", "--output", "json"])
        elif action == "scan_malware":
            cmd.extend(["windows.malfind", "--output", "json"])
        elif action == "dump_memory":
            pid = str(params.get("pid", ""))
            if not pid:
                raise ValueError("No PID specified for memory dump")
            _validate_pid(pid, "pid")
            cmd.extend(["windows.memdump", "--pid", pid, "--dump"])
        else:
            raise ValueError(f"Unknown action: {action}")

        return cmd

    async def _parse_output(self, action: str, stdout: str, stderr: str, returncode: int) -> Dict[str, Any]:
        result = {
            "action": action,
            "data": [],
            "summary": "",
        }

        if returncode != 0:
            result["error"] = stderr[:500]
            return result

        # Volatility 3 JSON output: one JSON object per line followed by a summary table
        if action in ("list_processes", "network_connections", "scan_malware"):
            items = []
            for line in stdout.strip().split("\n"):
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                    if isinstance(parsed, list):
                        items.extend(parsed)
                    else:
                        items.append(parsed)
                except json.JSONDecodeError:
                    continue

            if action == "list_processes":
                result["data"] = [
                    {"pid": p.get("PID"), "name": p.get("ImageFileName"), "ppid": p.get("PPID"),
                     "create_time": p.get("CreateTime"), "session": p.get("SessionId")}
                    for p in items[:200]
                ]
                result["summary"] = f"Found {len(items)} processes"
            elif action == "network_connections":
                result["data"] = items[:200]
                result["summary"] = f"Found {len(items)} network connections"
            elif action == "scan_malware":
                result["data"] = items[:100]
                result["summary"] = f"Found {len(items)} potential malware indicators"

        elif action == "image_info":
            info = {}
            for line in stdout.split("\n"):
                if ":" in line:
                    key, _, val = line.partition(":")
                    info[key.strip()] = val.strip()
            result["data"] = info
            result["summary"] = f"Image: {info.get('Image Name', 'unknown')}"

        elif action == "dump_memory":
            # Check for dumped file path
            match = re.search(r"Writing\s+(.+?\.dmp)", stdout)
            if match:
                result["data"] = [{"dump_path": match.group(1)}]
                result["summary"] = f"Dumped to {match.group(1)}"
            else:
                result["data"] = [{"stdout": stdout[:500]}]
                result["summary"] = "Memory dump completed"

        return result
