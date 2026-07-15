"""Enumerations for the Tool Manager system."""

from enum import Enum


class ToolType(str, Enum):
    """Operational category of tools."""

    RECON = "recon"  # Asset discovery, DNS, subdomain, port scanning
    SCANNER = "scanner"  # Vulnerability and service fingerprinting
    THREAT_INTEL = "threat_intel"  # CVE, IOC, threat actor intelligence
    DFIR = "dfir"  # Digital Forensics & Incident Response
    SIEM = "siem"  # Log ingestion and alert correlation
    REPORTING = "reporting"  # Report rendering and export
    BROWSER = "browser"  # Browser automation (Playwright)
    UTILITY = "utility"  # Shared helpers (WHOIS, screenshot, encoding)
    EXPLOITATION = "exploitation"  # Exploitation frameworks (Metasploit)
    C2 = "c2"  # Command & Control frameworks (Sliver)
    PHISHING = "phishing"  # Phishing campaign tools (Gophish)


class ToolStatus(str, Enum):
    """Runtime lifecycle of a tool."""

    INITIALIZING = "initializing"
    READY = "ready"
    BUSY = "busy"
    ERROR = "error"
    DISABLED = "disabled"
    SHUTDOWN = "shutdown"


class ExecutionStatus(str, Enum):
    """Terminal states for a single tool execution."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class CredentialType(str, Enum):
    """Credential types tools may require."""

    NONE = "none"
    API_KEY = "api_key"
    USERNAME_PASSWORD = "username_password"
    TOKEN = "token"
    CERTIFICATE = "certificate"
