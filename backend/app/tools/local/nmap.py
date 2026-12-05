# GhostForge AI — NmapTool
#
# Local network scanner using Nmap. Runs the nmap binary as a subprocess.
# Actions: quick_scan, full_scan, os_detection, vuln_scan

import re
import xml.etree.ElementTree as ET
from typing import Any, ClassVar, Dict, List

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType
from app.tools.local.base import LocalTool, _validate_hostname


class NmapTool(LocalTool):
    """Nmap network scanner — port scanning, service detection, OS fingerprinting."""

    TOOL_TYPE = ToolType.RECON
    SUPPORTED_ACTIONS: ClassVar[List[str]] = ["quick_scan", "full_scan", "os_detection", "vuln_scan"]
    TOOL_VERSION = "1.0.0"
    EXECUTABLE_NAME = "nmap"

    def __init__(self) -> None:
        metadata = ToolMetadata(
            name="nmap",
            description="Nmap — network port scanning, service detection, OS fingerprinting",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["recon", "network", "scanning", "local"],
        )
        super().__init__(metadata)

    def _build_command(self, action: str, params: Dict[str, Any]) -> List[str]:
        target = params.get("target", params.get("ip", ""))
        if not target:
            raise ValueError("No target specified (target or ip parameter)")

        # Validate target — accept IP, CIDR, or hostname
        _validate_hostname(target, "target")

        cmd = [self._executable_path, "-oX", "-"]  # XML output to stdout

        # Extract optional port parameter (e.g. "22", "80,443", "1-1000")
        user_ports = str(params.get("ports", "")).strip()
        if user_ports:
            if user_ports.startswith("-") or not re.match(r"^[0-9,\-]+$", user_ports):
                raise ValueError(f"Invalid port specification: {user_ports}")

        if action == "quick_scan":
            if user_ports:
                cmd.extend(["-p", user_ports, "-sV", "-T4"])
            else:
                cmd.extend(["--top-ports", "1000", "-sV", "-T4"])
        elif action == "full_scan":
            cmd.extend(["-p-", "-sV", "-sC", "-T4"])
        elif action == "os_detection":
            cmd.extend(["-O", "-sV", "-T4"])
        elif action == "vuln_scan":
            cmd.extend(["-sV", "--script", "vuln", "-T4"])
        else:
            cmd.extend(["-sV", "-T4"])

        cmd.append(target)
        return cmd

    async def _parse_output(self, action: str, stdout: str, stderr: str, returncode: int) -> Dict[str, Any]:
        import re
        result = {
            "action": action,
            "hosts": [],
            "total_hosts": 0,
            "total_ports": 0,
            "summary": "",
        }

        if returncode != 0:
            result["error"] = stderr[:500]
            return result

        try:
            root = ET.fromstring(stdout)
        except ET.ParseError:
            result["error"] = "Failed to parse nmap XML output"
            return result

        for host in root.findall(".//host"):
            host_info = {"addresses": [], "hostnames": [], "ports": [], "os": []}

            for addr in host.findall("address"):
                host_info["addresses"].append({
                    "addr": addr.get("addr", ""),
                    "type": addr.get("addrtype", ""),
                })

            for hname in host.findall("hostnames/hostname"):
                host_info["hostnames"].append(hname.get("name", ""))

            for port in host.findall("ports/port"):
                svc = port.find("service")
                port_info = {
                    "port": port.get("portid", ""),
                    "protocol": port.get("protocol", ""),
                                        "state": port.find("state").get("state", "unknown"),
                    "service": svc.get("name", "") if svc is not None else "",
                    "product": svc.get("product", "") if svc is not None else "",
                    "version": svc.get("version", "") if svc is not None else "",
                }
                host_info["ports"].append(port_info)

            for osmatch in host.findall("os/osmatch"):
                host_info["os"].append(osmatch.get("name", ""))

            result["hosts"].append(host_info)

        result["total_hosts"] = len(result["hosts"])
        result["total_ports"] = sum(len(h["ports"]) for h in result["hosts"])
        result["summary"] = f"Found {result['total_hosts']} hosts with {result['total_ports']} open ports"
        return result
