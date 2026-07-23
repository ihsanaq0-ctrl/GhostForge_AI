# GhostForge AI — User Guide

> **Audience:** Security operators, SOC analysts, and platform users.
> **Last updated:** July 2026

---

## Table of Contents

1. [Getting Started](#1-getting-started)
2. [Dashboard](#2-dashboard)
3. [AI Chat — The Main Interface](#3-ai-chat--the-main-interface)
4. [Security Operations](#4-security-operations)
5. [Threat Intelligence](#5-threat-intelligence)
6. [Red Team Operations](#6-red-team-operations)
7. [Administration](#7-administration)
8. [Browser Automation](#8-browser-automation)
9. [FAQ](#9-faq)

---

## 1. Getting Started

### 1.1 Logging In

Open the platform URL in your browser. You'll see the login screen:

```
https://your-server/
```

Enter your email and password. If you're a new user, contact your organization
admin to create an account. The default admin credentials (if enabled) are:

- **Email:** `admin@ghostforge.io`
- **Password:** `admin123!`

> **⚠️ Security:** Change the default admin password immediately after first
> login. The demo credentials mode is controlled by the
> `NEXT_PUBLIC_SHOW_DEMO_CREDENTIALS` environment variable.

### 1.2 Navigation

The header bar at the top of every page gives you access to the main sections:

| Link | Purpose |
|------|---------|
| **Dashboard** | High-level overview of alerts, cases, IOCs, and approvals |
| **AI Chat** | Natural-language control of the entire platform (the primary interface) |
| **Alerts** | Security event ingestion and management |
| **Cases** | Incident investigation tracking |
| **IOCs** | Threat intelligence — indicators of compromise |
| **Approvals** | High-risk action governance and voting |
| **Browser** | Playwright-powered browser automation |

Additional pages are linked from within each section or can be reached via the
AI Chat.

---

## 2. Dashboard

The dashboard provides a real-time summary of your security operations:

- **Total Alerts** — broken down by severity (critical, high, medium, low)
- **Active Cases** — ongoing investigations
- **Total IOCs** — indicators being tracked
- **Pending Approvals** — actions awaiting your vote
- **Recent Alerts** — the 5 most recent security events

Click any stat card to jump to the full view for that category.

---

## 3. AI Chat — The Main Interface

The AI Chat is the primary way to control GhostForge AI. It uses natural
language — just type what you want to do.

### 3.1 Connecting

The chat connects over a secure WebSocket. If the WebSocket connection fails,
it automatically falls back to REST API calls. Reconnection is automatic with
exponential backoff (up to 5 retries).

### 3.2 Available Commands

> If Ollama is not installed, the chatbot uses regex-based intent matching
> for these ~20 patterns. With Ollama, it understands a much wider range of
> natural language.

**Security Operations**

| You say | What happens |
|---------|-------------|
| `investigate IP 8.8.8.8` | Threat intelligence lookup on the IP address |
| `scan IP 10.0.0.1` | Vulnerability scan against a target |
| `check hash d41d8cd9...` | Look up a file hash against threat intel feeds |
| `secure my company network` | Multi-step security assessment (decomposes into sub-tasks) |
| `show alerts` | List recent security alerts |
| `show findings` | Show recent findings from campaigns |

**Tool Management**

| You say | What happens |
|---------|-------------|
| `deploy wazuh` | Deploy a Wazuh SIEM container via Docker |
| `deploy velociraptor` | Deploy Velociraptor DFIR server |
| `deploy misp` | Deploy MISP threat sharing platform |
| `deploy everything` | Deploy the full platform stack |
| `what's deployed?` | Show all active Docker deployments |
| `tear down misp` | Remove a deployed service |

**Platform Information**

| You say | What happens |
|---------|-------------|
| `show status` | Platform health — tools, agents, orchestrator |
| `what can you do?` | Show this command list |
| `what do you know about X` | Search agent memory for past findings |

### 3.3 Deploying Services from Chat

When you tell the chatbot to deploy a service, it:

1. Pulls the Docker image (if not already cached)
2. Starts the container with security hardening (read-only rootfs, no capabilities)
3. Attaches it to the GhostForge network
4. Monitors it with automatic cleanup after the TTL expires

**TTL (time-to-live) defaults:**

| Service | TTL |
|---------|-----|
| Wazuh | 7 days |
| Velociraptor | 7 days |
| MISP | 7 days |
| Metasploit | 1 day |
| Gophish | 1 day |
| Nmap, Nuclei | 1 hour |

---

## 4. Security Operations

### 4.1 Alerts

The Alerts page shows all security events ingested into the platform.
Each alert includes:

- **Severity:** Critical, High, Medium, Low
- **Source:** Where the alert came from
- **Status:** Open, Investigating, Resolved, etc.
- **MITRE ATT&CK mapping:** Technique IDs and names

**Actions:**
- Click **Detail** on any alert to see full information
- Use the filter buttons to view alerts by status
- Navigate between pages with the pagination controls

### 4.2 Cases

Cases group related alerts into investigations. Each case tracks:

- Linked alerts
- Status timeline
- Severity level

**Actions:**
- Click **New Case** to create an investigation
- Click **Detail** to view case information
- Update the case status (Investigating, Contained, Resolved)

### 4.3 Approvals

High-risk actions require approval from authorized users. The Approvals
page shows pending, approved, denied, and expired requests.

**How voting works:**
1. Click **Vote** on a pending approval
2. Review the action details and risk justification
3. Cast your vote — **Approve** or **Deny**
4. Optionally add a reason for your vote

---

## 5. Threat Intelligence

The IOCs (Indicators of Compromise) page tracks:

- IP addresses
- File hashes (MD5, SHA1, SHA256)
- Domains and URLs
- Relationships between indicators

**TLP labels** control information sharing:
- **TLP:RED** — Not for disclosure
- **TLP:AMBER** — Limited disclosure
- **TLP:GREEN** — Community-wide
- **TLP:WHITE** — Unlimited

### 5.1 Memory Explorer

The Memory page lets you search the platform's stored knowledge — past
investigations, findings, and agent learnings.

```
Try searching: "phishing", "IP 8.8.8.8", "ransomware"
```

### 5.2 Knowledge Graph

The Knowledge Graph visualizes entities and their relationships across
all investigations and threat intel data.

---

## 6. Red Team Operations

> **⚠️ Authorized use only.** Red team features require explicit authorization
> and organization admin permissions. All actions are logged in the audit trail.

### 6.1 Campaigns

Create and manage multi-phase penetration testing campaigns:

1. Click **+ New Campaign**
2. Enter the target (IP, domain, or CIDR range)
3. Launch the campaign
4. Track progress through each phase

Phases: Recon → Scanning → Verification → Exploitation → Reporting

### 6.2 Payload Generator

Generate payloads for authorized security assessments:

- Windows Executable / DLL
- Linux ELF
- macOS Mach-O
- PowerShell Script
- Python Script

### 6.3 C2 Operations

View active C2 beacons and manage infrastructure. Deploy C2 servers
via the AI Chat.

### 6.4 Purple Team

Run coordinated purple team exercises that combine red and blue team
actions. Results show detection coverage gaps and improvement areas.

---

## 7. Administration

### 7.1 Admin Page

The Admin page shows system-level metrics:
- Active users
- Organizations
- Audit log entries

### 7.2 Audit Log

Every action in the platform is logged — who did what, when, and from
where. Use the filter to search by action or resource type.

---

## 8. Browser Automation

The Browser tool provides Playwright-powered browser automation for
security dashboard navigation and data extraction.

**Available actions:**

| Action | What it does |
|--------|-------------|
| Navigate | Load a URL |
| Screenshot | Capture page screenshot |
| Extract Text | Get visible text |
| Extract Table | Parse HTML table to JSON |
| Fill Form | Fill and submit forms |
| Click | Click an element |
| Get HTML | Get page HTML source |
| Execute JS | Run custom JavaScript |

> **Security:** JavaScript execution is sandboxed — network requests to
> private IPs, cloud metadata endpoints, and internal services are blocked
> by route interception.

---

## 9. FAQ

**Q: What happens if Ollama is not installed?**
A: The chatbot falls back to regex-based intent matching (~20 patterns).
For full natural language understanding, the auto-installer will attempt
to download and start Ollama when the backend starts. See the deployment
guide for manual installation steps.

**Q: Can I use GhostForge without Docker?**
A: Some features require Docker (service deployment, tool execution).
The core API, chatbot, and frontend can run without it, but local tools
(Nmap, Nuclei, YARA, Volatility) need to be installed on the host.

**Q: Where are my conversations stored?**
A: Chat conversations are kept in memory for 1 hour of inactivity,
with up to 50 messages per conversation. They are not persisted to
the database in the default configuration.

**Q: How do I reset my password?**
A: Contact your organization admin. Password reset via email is not
yet implemented.

**Q: What data is logged?**
A: All actions are recorded in the audit log — user identity, action
type, timestamp, and IP address. Error logs are written to the `logs/`
directory with automatic rotation.
