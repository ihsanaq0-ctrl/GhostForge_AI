"""
GhostForge AI — Load Test Suite (Locust)

Usage:
  cd backend
  .venv\Scripts\python.exe -m locust -f ..\tests\load\locustfile.py --host=http://localhost:8000

This file benchmarks key API endpoints under concurrent load.
"""

from locust import HttpUser, task, between
import os


class GhostForgeUser(HttpUser):
    """Simulates a SOC analyst using GhostForge AI."""

    wait_time = between(1, 3)
    token = None

    def on_start(self):
        """Authenticate and store JWT token."""
        email = os.getenv("LOCUST_USER")
        password = os.getenv("LOCUST_PASS")
        if not email or not password:
            return
        resp = self.client.post("/api/v1/auth/login", json={
            "email": email,
            "password": password,
        })
        if resp.status_code == 200:
            self.token = resp.json().get("access_token")

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    # ── Health & Status ──
    @task(5)
    def health_check(self):
        self.client.get("/api/v1/health")

    @task(3)
    def status_check(self):
        self.client.get("/api/v1/status", headers=self.headers)

    # ── Auth ──
    @task(2)
    def current_user(self):
        self.client.get("/api/v1/auth/me", headers=self.headers)

    # ── Alerts ──
    @task(4)
    def list_alerts(self):
        self.client.get("/api/v1/alerts", headers=self.headers)

    @task(2)
    def list_alerts_with_filter(self):
        self.client.get("/api/v1/alerts?severity=high&status=open", headers=self.headers)

    # ── Cases ──
    @task(3)
    def list_cases(self):
        self.client.get("/api/v1/cases", headers=self.headers)

    # ── IOCs ──
    @task(3)
    def list_iocs(self):
        self.client.get("/api/v1/iocs", headers=self.headers)

    # ── Chat ──
    @task(1)
    def send_chat_message(self):
        self.client.post("/api/v1/chat/message", json={
            "message": "Summarize active alerts",
        }, headers=self.headers)

    # ── Integrations ──
    @task(2)
    def list_integrations(self):
        self.client.get("/api/v1/integrations", headers=self.headers)

    # ── Orchestration ──
    @task(1)
    def orchestration_status(self):
        self.client.get("/api/v1/orchestration/summary", headers=self.headers)