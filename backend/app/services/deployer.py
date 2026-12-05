# GhostForge AI — Docker Service Deployer
#
# Manages Docker containers for security tools on demand.
# The chatbot can deploy, monitor, and tear down services
# (Wazuh, Velociraptor, MISP, etc.) entirely through conversation.

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import docker
from docker.errors import DockerException, NotFound

from app.core.config import settings

logger = logging.getLogger(__name__)


class Deployment:
    """Tracks a single deployed service."""
    def __init__(self, service_name: str, container_id: str, config: Dict[str, Any],
                 created_at: float):
        self.service_name = service_name
        self.container_id = container_id
        self.config = config
        self.created_at = created_at
        self.last_health_check: Optional[bool] = None
        self.health_check_count: int = 0


class DockerDeployer:
    """Deploys, monitors, and tears down Docker containers for security tools.

    Thread-safe: all state mutations are protected by an asyncio.Lock.
    """

    MAX_CONCURRENT = 5
    DEFAULT_TTL = {                       # hours before auto-cleanup
        "wazuh": 168,                      # 7 days
        "velociraptor": 168,              # 7 days
        "misp": 168,                       # 7 days
        "metasploit": 24,                  # 1 day
        "gophish": 24,                     # 1 day
        "nmap": 1,                         # 1 hour (single-use)
        "nuclei": 1,                       # 1 hour (single-use)
    }

    def __init__(self) -> None:
        self._client: Optional[docker.DockerClient] = None
        self._deployments: Dict[str, Deployment] = {}  # service_name -> Deployment
        self._lock = asyncio.Lock()
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self) -> None:
        """Initialize Docker client and start cleanup loop."""
        await self._ensure_client()
        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        logger.info("DockerDeployer started")

    async def stop(self) -> None:
        """Stop cleanup loop."""
        self._running = False
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
        # Teardown all deployments
        async with self._lock:
            for name in list(self._deployments.keys()):
                await self._teardown(name)
        logger.info("DockerDeployer stopped")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def deploy(self, service_name: str, config: Optional[Dict[str, Any]] = None) -> Tuple[bool, str]:
        """Deploy a predefined service container (no caller container overrides permitted)."""
        if config:
            return False, "Custom container configuration overrides are disabled for security."

        async with self._lock:
            await self._ensure_client()

            # Check concurrent limit
            if len(self._deployments) >= self.MAX_CONCURRENT:
                return False, f"Max concurrent deployments ({self.MAX_CONCURRENT}) reached. Tear one down first."

            # Check if already deployed
            if service_name in self._deployments:
                dep = self._deployments[service_name]
                try:
                    container = await asyncio.to_thread(self._client.containers.get, dep.container_id)
                    if container.status == "running":
                        return True, f"{service_name} is already deployed (container: {dep.container_id[:12]})"
                except NotFound:
                    pass  # stale record — redeploy

            # Get service definition (strictly predefined)
            svc = _SERVICE_DEFINITIONS.get(service_name)
            if svc is None:
                return False, f"Unknown service: {service_name}. Available: {', '.join(_SERVICE_DEFINITIONS.keys())}"

            image = svc["image"]

            # Strict image allowlist check (no catch-all docker.io/)
            allowed_prefixes = {
                "wazuh/wazuh-manager:",
                "ghcr.io/velociraptor/velociraptor:",
                "harvarditsecurity/misp:",
                "metasploitframework/metasploit-framework:",
                "gophish/gophish:",
                "ollama/ollama:",
            }
            if not any(image.startswith(prefix) for prefix in allowed_prefixes):
                logger.warning(f"Blocked deployment of non-allowlisted image: {image}")
                return False, f"Image '{image}' is not in the deployment allowlist."

            try:
                logger.info(f"Pulling image: {image}")
                await asyncio.to_thread(self._client.images.pull, image)
            except Exception as e:
                logger.warning(f"Image pull failed (may already exist): {e}")

            container_config = {
                "image": image,
                "name": f"ghostforge-{service_name}-{int(time.time())}",
                "detach": True,
                "ports": dict(svc.get("ports", {})),
                "environment": dict(svc.get("environment", {})),
                "volumes": dict(svc.get("volumes", {})),
                "network": svc.get("network", "ghostforge-network"),
                "restart_policy": {"Name": "unless-stopped"},
                # Security hardening
                "read_only": True,
                "cap_drop": ["ALL"],
                "security_opt": ["no-new-privileges:true"],
                "tmpfs": {"/tmp": "size=64M"},
            }

            limits = svc.get("limits", {})
            if limits:
                container_config["mem_limit"] = limits.get("memory", "2g")
                container_config["nano_cpus"] = limits.get("cpu", 1) * 1_000_000_000

            try:
                container = await asyncio.to_thread(self._client.containers.run, **container_config)
                dep = Deployment(
                    service_name=service_name,
                    container_id=container.id,
                    config=dict(svc),
                    created_at=time.time(),
                )
                self._deployments[service_name] = dep
                logger.info(f"Deployed {service_name} (container: {container.id[:12]})")
                return True, f"{service_name} deployed (container: {container.id[:12]})"
            except DockerException as e:
                return False, f"Deployment failed: {e}"

    async def teardown(self, service_name: str) -> Tuple[bool, str]:
        """Stop and remove a deployed service."""
        async with self._lock:
            return await self._teardown(service_name)

    async def _teardown(self, service_name: str) -> Tuple[bool, str]:
        dep = self._deployments.pop(service_name, None)
        if dep is None:
            return False, f"{service_name} is not deployed"

        try:
            await self._ensure_client()
            container = await asyncio.to_thread(self._client.containers.get, dep.container_id)
            await asyncio.to_thread(container.stop, timeout=10)
            await asyncio.to_thread(container.remove)
            logger.info(f"Tore down {service_name} (container: {dep.container_id[:12]})")
            return True, f"{service_name} torn down"
        except NotFound:
            return True, f"{service_name} already removed"
        except DockerException as e:
            return False, f"Teardown failed: {e}"

    async def get_status(self, service_name: str) -> Dict[str, Any]:
        """Get health and status of a deployed service."""
        async with self._lock:
            dep = self._deployments.get(service_name)
            if dep is None:
                return {"status": "not_deployed", "service_name": service_name}

            try:
                await self._ensure_client()
                container = await asyncio.to_thread(self._client.containers.get, dep.container_id)
                status = container.status
                logs = (
                    (await asyncio.to_thread(container.logs, tail=20)).decode("utf-8", errors="replace")
                    if status == "running"
                    else ""
                )
                return {
                    "status": status,
                    "service_name": service_name,
                    "container_id": dep.container_id[:12],
                    "created_at": dep.created_at,
                    "uptime_hours": round((time.time() - dep.created_at) / 3600, 1),
                    "recent_logs": logs[:500],
                }
            except NotFound:
                return {"status": "removed", "service_name": service_name}

    async def list_deployments(self) -> List[Dict[str, Any]]:
        """List all active deployments."""
        async with self._lock:
            results = []
            for name, dep in list(self._deployments.items()):
                try:
                    await self._ensure_client()
                    container = await asyncio.to_thread(self._client.containers.get, dep.container_id)
                    results.append({
                        "name": name,
                        "container_id": dep.container_id[:12],
                        "status": container.status,
                        "uptime_hours": round((time.time() - dep.created_at) / 3600, 1),
                    })
                except NotFound:
                    results.append({"name": name, "status": "removed"})
            return results

    async def health_check(self) -> Dict[str, Any]:
        """Check Docker daemon and deployment health."""
        try:
            await self._ensure_client()
            info = await asyncio.to_thread(self._client.info)
            deployments = await self.list_deployments()
            return {
                "healthy": True,
                "docker_version": info.get("ServerVersion", "unknown"),
                "active_deployments": len(deployments),
                "deployments": deployments,
            }
        except Exception as e:
            return {"healthy": False, "error": str(e)}

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _ensure_client(self) -> None:
        """Lazy-init Docker client without blocking the event loop."""
        if self._client is None:
            try:
                client = await asyncio.to_thread(docker.from_env)
                await asyncio.to_thread(client.ping)
                self._client = client
                logger.warning(
                    "DockerDeployer connected to the Docker daemon socket. "
                    "Restrict deployer access via RBAC and UNSAFE_FEATURES_ENABLED."
                )
            except DockerException as e:
                logger.warning(f"Docker not available: {e}")
                raise

    async def _cleanup_loop(self) -> None:
        """Periodic cleanup of expired deployments."""
        while self._running:
            await asyncio.sleep(600)  # every 10 minutes
            try:
                async with self._lock:
                    now = time.time()
                    for name, dep in list(self._deployments.items()):
                        ttl_hours = self.DEFAULT_TTL.get(name, 24)
                        age_hours = (now - dep.created_at) / 3600
                        if age_hours > ttl_hours:
                            logger.info(f"Auto-cleanup: {name} (age: {age_hours:.1f}h > TTL: {ttl_hours}h)")
                            await self._teardown(name)
            except Exception as e:
                logger.error(f"Cleanup loop error: {e}")


# ======================================================================
# Predefined service definitions
# ======================================================================

_SERVICE_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "wazuh": {
        "image": "wazuh/wazuh-manager:4.7",
        "ports": {"55000/tcp": 55000, "1514/tcp": 1514, "1515/tcp": 1515, "1516/tcp": 1516},
        "environment": {},
        "volumes": {},
        "network": "ghostforge-network",
        "limits": {"memory": "2g", "cpu": 1},
    },
    "velociraptor": {
        "image": "ghcr.io/velociraptor/velociraptor:latest",
        "ports": {"8001/tcp": 8001},
        "environment": {},
        "volumes": {},
        "network": "ghostforge-network",
        "limits": {"memory": "1g", "cpu": 1},
    },
    "misp": {
        "image": "harvarditsecurity/misp:latest",
        "ports": {"443/tcp": 8443, "80/tcp": 8080},
        "environment": {
            "MYSQL_HOST": "misp-db",
            "MYSQL_DATABASE": "misp",
            "MYSQL_USER": "misp",
            "MYSQL_PASSWORD": "misp",
        },
        "volumes": {},
        "network": "ghostforge-network",
        "limits": {"memory": "4g", "cpu": 2},
    },
    "metasploit": {
        "image": "metasploitframework/metasploit-framework:latest",
        "ports": {"55553/tcp": 55553},
        "environment": {"MSF_GRPC_HOST": "0.0.0.0"},
        "volumes": {},
        "network": "ghostforge-network",
        "limits": {"memory": "2g", "cpu": 2},
    },
    "gophish": {
        "image": "gophish/gophish:latest",
        "ports": {"3333/tcp": 3333, "80/tcp": 8081, "443/tcp": 4433},
        "environment": {},
        "volumes": {},
        "network": "ghostforge-network",
        "limits": {"memory": "512m", "cpu": 1},
    },
    "ollama": {
        "image": "ollama/ollama:latest",
        "ports": {"11434/tcp": 11434},
        "environment": {},
        "volumes": {"/home/ollama/.ollama": "/root/.ollama"},
        "network": "ghostforge-network",
        "limits": {"memory": "8g", "cpu": 4},
    },
}


# ======================================================================
# Singleton
# ======================================================================

_deployer: Optional[DockerDeployer] = None


def get_deployer() -> DockerDeployer:
    """Get the DockerDeployer singleton."""
    global _deployer
    if _deployer is None:
        _deployer = DockerDeployer()
    return _deployer
