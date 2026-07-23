# Integrations

This directory will contain standalone integration modules for external tools.
The actual integration implementations live in `backend/app/tools/integrations/`.

Planned:
- `abuseipdb/` — AbuseIPDB threat intel feed connector
- `misp/` — MISP threat sharing platform integration
- `nmap/` — Nmap wrapper service
- `nuclei/` — Nuclei scanner service
- `otx/` — AlienVault OTX integration
- `playwright/` — Browser automation service
- `sigma/` — Sigma rule management
- `velociraptor/` — Velociraptor DFIR integration
- `wazuh/` — Wazuh SIEM integration

These were initially planned as standalone microservices but are currently
bundled in the backend for simplicity. They may be split out in a future
release if independent scaling or security boundaries require it.
