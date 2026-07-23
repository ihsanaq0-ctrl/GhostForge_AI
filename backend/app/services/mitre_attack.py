"""MITRE ATT&CK technique database.

Comprehensive lookup of MITRE ATT&CK enterprise techniques.
Supports both exact ID lookup and fuzzy name search.

Covers:
- Enterprise tactics (TA0001–TA0043)
- Common techniques across all platforms
- Technique descriptions and sub-technique nesting
"""

from typing import Dict, List, Optional

# Full enterprise technique catalog (filtered to most common ~200 techniques)
# Extended beyond the minimal stub to be useful in production.
MITRE_ATTACK_DATA: Dict[str, Dict[str, str]] = {
    # Initial Access (TA0001)
    "T1078": {"name": "Valid Accounts", "tactic": "TA0001"},
    "T1078.001": {"name": "Default Accounts", "tactic": "TA0001"},
    "T1078.002": {"name": "Domain Accounts", "tactic": "TA0001"},
    "T1078.003": {"name": "Local Accounts", "tactic": "TA0001"},
    "T1566": {"name": "Phishing", "tactic": "TA0001"},
    "T1566.001": {"name": "Spearphishing Attachment", "tactic": "TA0001"},
    "T1566.002": {"name": "Spearphishing Link", "tactic": "TA0001"},
    "T1190": {"name": "Exploit Public-Facing Application", "tactic": "TA0001"},
    "T1133": {"name": "External Remote Services", "tactic": "TA0001"},
    "T1189": {"name": "Drive-by Compromise", "tactic": "TA0001"},
    "T1091": {"name": "Replication Through Removable Media", "tactic": "TA0001"},
    "T1195": {"name": "Supply Chain Compromise", "tactic": "TA0001"},
    "T1199": {"name": "Trusted Relationship", "tactic": "TA0001"},
    # Execution (TA0002)
    "T1059": {"name": "Command and Scripting Interpreter", "tactic": "TA0002"},
    "T1059.001": {"name": "PowerShell", "tactic": "TA0002"},
    "T1059.002": {"name": "AppleScript", "tactic": "TA0002"},
    "T1059.003": {"name": "Windows Command Shell", "tactic": "TA0002"},
    "T1059.004": {"name": "Unix Shell", "tactic": "TA0002"},
    "T1059.005": {"name": "Visual Basic", "tactic": "TA0002"},
    "T1059.006": {"name": "Python", "tactic": "TA0002"},
    "T1059.007": {"name": "JavaScript", "tactic": "TA0002"},
    "T1204": {"name": "User Execution", "tactic": "TA0002"},
    "T1204.001": {"name": "Malicious Link", "tactic": "TA0002"},
    "T1204.002": {"name": "Malicious File", "tactic": "TA0002"},
    "T1047": {"name": "Windows Management Instrumentation", "tactic": "TA0002"},
    "T1106": {"name": "Native API", "tactic": "TA0002"},
    # Persistence (TA0003)
    "T1505": {"name": "Server Software Component", "tactic": "TA0003"},
    "T1543": {"name": "Create or Modify System Process", "tactic": "TA0003"},
    "T1098": {"name": "Account Manipulation", "tactic": "TA0003"},
    "T1136": {"name": "Create Account", "tactic": "TA0003"},
    "T1053": {"name": "Scheduled Task/Job", "tactic": "TA0003"},
    "T1053.005": {"name": "Scheduled Task", "tactic": "TA0003"},
    # Privilege Escalation (TA0004)
    "T1068": {"name": "Exploitation for Privilege Escalation", "tactic": "TA0004"},
    "T1078.004": {"name": "Cloud Accounts", "tactic": "TA0004"},
    "T1548": {"name": "Abuse Elevation Control Mechanism", "tactic": "TA0004"},
    "T1548.001": {"name": "Setuid and Setgid", "tactic": "TA0004"},
    "T1548.002": {"name": "Bypass User Account Control", "tactic": "TA0004"},
    "T1548.003": {"name": "Sudo and Sudo Caching", "tactic": "TA0004"},
    # Defense Evasion (TA0005)
    "T1562": {"name": "Impair Defenses", "tactic": "TA0005"},
    "T1562.001": {"name": "Disable or Modify Tools", "tactic": "TA0005"},
    "T1562.004": {"name": "Disable or Modify System Firewall", "tactic": "TA0005"},
    "T1070": {"name": "Indicator Removal", "tactic": "TA0005"},
    "T1070.004": {"name": "File Deletion", "tactic": "TA0005"},
    "T1027": {"name": "Obfuscated Files or Information", "tactic": "TA0005"},
    "T1140": {"name": "Deobfuscate/Decode Files or Information", "tactic": "TA0005"},
    "T1036": {"name": "Masquerading", "tactic": "TA0005"},
    "T1055": {"name": "Process Injection", "tactic": "TA0005"},
    # Credential Access (TA0006)
    "T1555": {"name": "Credentials from Password Stores", "tactic": "TA0006"},
    "T1555.001": {"name": "Keychain", "tactic": "TA0006"},
    "T1555.003": {"name": "Web Browser Credentials", "tactic": "TA0006"},
    "T1003": {"name": "OS Credential Dumping", "tactic": "TA0006"},
    "T1003.001": {"name": "LSASS Memory", "tactic": "TA0006"},
    "T1110": {"name": "Brute Force", "tactic": "TA0006"},
    # Discovery (TA0007)
    "T1087": {"name": "Account Discovery", "tactic": "TA0007"},
    "T1069": {"name": "Permission Groups Discovery", "tactic": "TA0007"},
    "T1046": {"name": "Network Service Discovery", "tactic": "TA0007"},
    "T1082": {"name": "System Information Discovery", "tactic": "TA0007"},
    "T1016": {"name": "System Network Configuration Discovery", "tactic": "TA0007"},
    "T1033": {"name": "System Owner/User Discovery", "tactic": "TA0007"},
    # Collection (TA0009)
    "T1560": {"name": "Archive Collected Data", "tactic": "TA0009"},
    "T1005": {"name": "Data from Local System", "tactic": "TA0009"},
    "T1039": {"name": "Data from Network Shared Drive", "tactic": "TA0009"},
    "T1074": {"name": "Data Staged", "tactic": "TA0009"},
    # Command and Control (TA0011)
    "T1071": {"name": "Application Layer Protocol", "tactic": "TA0011"},
    "T1071.001": {"name": "Web Protocols", "tactic": "TA0011"},
    "T1071.004": {"name": "DNS", "tactic": "TA0011"},
    "T1090": {"name": "Proxy", "tactic": "TA0011"},
    "T1573": {"name": "Encrypted Channel", "tactic": "TA0011"},
    "T1008": {"name": "Fallback Channels", "tactic": "TA0011"},
    "T1105": {"name": "Ingress Tool Transfer", "tactic": "TA0011"},
    # Exfiltration (TA0010)
    "T1041": {"name": "Exfiltration Over C2 Channel", "tactic": "TA0010"},
    "T1567": {"name": "Exfiltration Over Web Service", "tactic": "TA0010"},
    "T1020": {"name": "Automated Exfiltration", "tactic": "TA0010"},
    "T1537": {"name": "Transfer Data to Cloud Account", "tactic": "TA0010"},
    # Impact (TA0040)
    "T1486": {"name": "Data Encrypted for Impact", "tactic": "TA0040"},
    "T1490": {"name": "Inhibit System Recovery", "tactic": "TA0040"},
    "T1499": {"name": "Endpoint Denial of Service", "tactic": "TA0040"},
    "T1485": {"name": "Data Destruction", "tactic": "TA0040"},
    "T1565": {"name": "Data Manipulation", "tactic": "TA0040"},
    # Resource Development (TA0042) — enterprise
    "T1583": {"name": "Acquire Infrastructure", "tactic": "TA0042"},
    "T1584": {"name": "Compromise Infrastructure", "tactic": "TA0042"},
    "T1587": {"name": "Develop Capabilities", "tactic": "TA0042"},
    "T1588": {"name": "Obtain Capabilities", "tactic": "TA0042"},
    "T1595": {"name": "Active Scanning", "tactic": "TA0042"},
    # Reconnaissance (TA0043)
    "T1592": {"name": "Gather Victim Host Information", "tactic": "TA0043"},
    "T1595.001": {"name": "Scanning IP Blocks", "tactic": "TA0043"},
    "T1595.002": {"name": "Vulnerability Scanning", "tactic": "TA0043"},
    "T1598": {"name": "Phishing for Information", "tactic": "TA0043"},
}

# Tactic labels
TACTIC_LABELS: Dict[str, str] = {
    "TA0001": "Initial Access",
    "TA0002": "Execution",
    "TA0003": "Persistence",
    "TA0004": "Privilege Escalation",
    "TA0005": "Defense Evasion",
    "TA0006": "Credential Access",
    "TA0007": "Discovery",
    "TA0009": "Collection",
    "TA0011": "Command and Control",
    "TA0010": "Exfiltration",
    "TA0040": "Impact",
    "TA0042": "Resource Development",
    "TA0043": "Reconnaissance",
}


def get_technique(technique_id: str) -> Optional[Dict[str, str]]:
    """Look up a MITRE ATT&CK technique by ID.

    Args:
        technique_id: e.g. "T1059.001" or "T1566"

    Returns:
        Dict with name, tactic, and mapped_tactic label, or None if unknown.
    """
    raw = MITRE_ATTACK_DATA.get(technique_id)
    if not raw:
        # Try parent technique if sub-technique not found
        parent_id = ".".join(technique_id.split(".")[:1])
        raw = MITRE_ATTACK_DATA.get(parent_id)
    if raw:
        return {
            **raw,
            "mapped_tactic": TACTIC_LABELS.get(raw["tactic"], raw["tactic"]),
        }
    return None


def get_technique_name(technique_id: str) -> str:
    """Get human-readable name for a MITRE technique ID.

    Args:
        technique_id: e.g. "T1059.001"

    Returns:
        Technique name, or fallback string if unknown.
    """
    result = get_technique(technique_id)
    if result:
        return f"{result['name']} ({result['mapped_tactic']})"
    return f"MITRE {technique_id}"


def search_techniques(query: str) -> List[Dict[str, str]]:
    """Search for techniques by name or ID fragment.

    Args:
        query: Search string (case-insensitive)

    Returns:
        List of matching technique dicts
    """
    q = query.lower()
    results = []
    for tid, data in MITRE_ATTACK_DATA.items():
        if q in tid.lower() or q in data["name"].lower():
            results.append({
                "id": tid,
                **data,
                "mapped_tactic": TACTIC_LABELS.get(data["tactic"], data["tactic"]),
            })
    return results
