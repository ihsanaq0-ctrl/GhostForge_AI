"""Tests for Phase D2 infrastructure, deployment, and network security fixes."""

from pathlib import Path
import importlib

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.config import settings
import app.core.limiter as limiter_module
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_health_probes_bypass_host_and_https_redirect_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """K8s pod-IP HTTP probes succeed while untrusted hosts and non-TLS API calls are blocked."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ALLOWED_HOSTS", ["api.ghostforge.ai", "localhost"])

    prod_app = create_app()
    client = TestClient(prod_app, raise_server_exceptions=False)

    # Pod-IP HTTP liveness and readiness probes must bypass TrustedHost and HTTPS redirect
    for probe_path in ("/health", "/api/v1/health/liveness", "/api/v1/health/readiness"):
        resp = client.get(
            probe_path,
            headers={"Host": "10.244.1.42:8000"},
            follow_redirects=False,
        )
        assert resp.status_code in (200, 503), (
            f"Probe {probe_path} failed unexpectedly with {resp.status_code}: {resp.text}"
        )

    # Untrusted Host on API route must still be rejected by TrustedHostMiddleware (400)
    untrusted_resp = client.get(
        "/api/v1/organizations",
        headers={"Host": "evil.attacker.com"},
        follow_redirects=False,
    )
    assert untrusted_resp.status_code == 400

    # Trusted Host without X-Forwarded-Proto: https must be 301-redirected in production
    plain_http_resp = client.get(
        "/api/v1/organizations",
        headers={"Host": "api.ghostforge.ai"},
        follow_redirects=False,
    )
    assert plain_http_resp.status_code == 301
    assert plain_http_resp.headers["location"].startswith("https://api.ghostforge.ai/")


def test_rate_limiter_uses_redis_fallback_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rate limiter configures Redis storage with in-memory fallback outside local/test."""
    assert getattr(limiter_module.limiter, "_in_memory_fallback_enabled", False) is True

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "REDIS_URL", "redis://localhost:6399/0")
    reloaded = importlib.reload(limiter_module)
    try:
        assert reloaded._use_redis is True
        assert getattr(reloaded.limiter, "_in_memory_fallback_enabled", False) is True
        assert reloaded.limiter._storage_options == {
            "socket_connect_timeout": 1,
            "socket_timeout": 1,
        }
    finally:
        monkeypatch.undo()
        importlib.reload(limiter_module)


def test_docker_compose_and_k8s_manifests_aligned() -> None:
    """Docker Compose and Kubernetes manifests satisfy Phase D2 hardening checks."""
    compose_path = REPO_ROOT / "docker-compose.yml"
    compose_data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    assert compose_data["services"]["qdrant"]["image"] == "qdrant/qdrant:v1.7.4"
    backend_svc = compose_data["services"]["backend"]
    backend_cmd = backend_svc["command"]
    assert "${WORKERS:-1}" in backend_cmd
    secret_env = str(backend_svc["environment"]["SECRET_KEY"])
    default_secret = secret_env.split(":-", 1)[1].rstrip("}")
    assert len(default_secret) >= 32
    assert "ENVIRONMENT" in backend_svc["environment"]

    # K8s ConfigMap uses ENVIRONMENT (not APP_ENV)
    cm_data = yaml.safe_load(
        (REPO_ROOT / "infra/k8s/01-configmap.yaml").read_text(encoding="utf-8")
    )
    assert cm_data["data"].get("ENVIRONMENT") == "production"
    assert "APP_ENV" not in cm_data["data"]

    # K8s Qdrant StatefulSet + Service align image, ports, and /healthz probes
    qdrant_docs = list(
        yaml.safe_load_all(
            (REPO_ROOT / "infra/k8s/12-qdrant.yaml").read_text(encoding="utf-8")
        )
    )
    sts, q_svc = qdrant_docs[0], qdrant_docs[1]
    container = sts["spec"]["template"]["spec"]["containers"][0]
    assert container["image"] == "qdrant/qdrant:v1.7.4"
    assert container["livenessProbe"]["httpGet"]["path"] == "/healthz"
    assert container["readinessProbe"]["httpGet"]["path"] == "/healthz"
    c_ports = {p["containerPort"]: p["name"] for p in container["ports"]}
    assert c_ports == {6333: "http", 6334: "grpc"}
    svc_ports = {p["port"]: p["name"] for p in q_svc["spec"]["ports"]}
    assert svc_ports == {6333: "http", 6334: "grpc"}

    # K8s Backend deployment stays single-replica while in-memory state exists
    backend_docs = list(
        yaml.safe_load_all(
            (REPO_ROOT / "infra/k8s/20-backend.yaml").read_text(encoding="utf-8")
        )
    )
    deploy, hpa, pdb = backend_docs[0], backend_docs[2], backend_docs[3]
    assert deploy["spec"]["replicas"] == 1
    assert hpa["spec"]["minReplicas"] == 1
    assert hpa["spec"]["maxReplicas"] == 1
    assert pdb["spec"]["minAvailable"] == 0
