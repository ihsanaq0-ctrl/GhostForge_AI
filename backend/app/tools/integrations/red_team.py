"""Red team tool integrations — Metasploit, Sliver C2, Gophish.

All three follow the self-hosted-server pattern: connect to a local/remote
server via its API protocol. The platform does not bundle these tools —
operators must run their own infrastructure.
"""

import asyncio
import logging
from typing import Any, Dict

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from app.tools.integrations.base import BaseIntegrationTool, IntegrationResult

logger = logging.getLogger(__name__)

# ======================================================================
# MetasploitTool — msfrpc (msgpack-over-TCP)
# ======================================================================


class MetasploitTool(BaseIntegrationTool):
    """Metasploit Framework integration via msfrpc (msgpack-over-TCP).

    Requires a running msfrpcd daemon (part of Metasploit Framework).
    """

    TOOL_TYPE = ToolType.EXPLOITATION
    SUPPORTED_ACTIONS = [
        "exploit", "post_exploit", "list_sessions",
        "list_workspaces", "health_check",
    ]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(self, host: str = "127.0.0.1", port: int = 55553, password: str = "") -> None:
        metadata = ToolMetadata(
            name="metasploit",
            description="Metasploit Framework — exploitation and post-exploitation via msfrpc",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.USERNAME_PASSWORD,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["red_team", "exploitation", "metasploit"],
            config={"host": host, "port": port},
        )
        super().__init__(metadata)
        self._host = host
        self._port = port
        self._password = password
        self._config_ok = bool(host and password)
        self._config_message = "Metasploit not configured — set METASPLOIT_HOST and METASPLOIT_PASSWORD"

    async def initialize(self) -> None:
        if self._config_ok:
            logger.info("Metasploit tool configured (msfrpc)")

    async def _fetch_impl(self, action: str, params: Dict[str, Any]) -> IntegrationResult:
        if action == "health_check":
            return await self._do_health_check()

        try:
            import msgpack
        except ImportError:
            return IntegrationResult(
                success=False,
                errors=["msgpack library not installed — run: pip install msgpack"],
            )

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=5,
            )
        except Exception as e:
            return IntegrationResult(
                success=False,
                errors=[f"Cannot connect to msfrpc at {self._host}:{self._port}: {e}"],
            )

        _MAX_FRAME_BYTES = 16 * 1024 * 1024

        async def _rpc_call(payload: Dict[str, Any], read_timeout: float = 10.0) -> Any:
            writer.write(msgpack.packb(payload))
            await writer.drain()
            hdr = await asyncio.wait_for(reader.readexactly(4), timeout=5)
            frame_size = int.from_bytes(hdr, "big")
            if frame_size <= 0 or frame_size > _MAX_FRAME_BYTES:
                raise ValueError(f"Invalid msfrpc response frame size: {frame_size}")
            body = await asyncio.wait_for(reader.readexactly(frame_size), timeout=read_timeout)
            return msgpack.unpackb(body, strict_map_key=False)

        try:
            auth_result = await _rpc_call({
                "method": "auth.login",
                "username": "msf",
                "password": self._password,
            })

            if auth_result.get(b"result") != b"success":
                return IntegrationResult(
                    success=False,
                    errors=["msfrpc authentication failed — check METASPLOIT_PASSWORD"],
                )

            raw_token = auth_result.get(b"token") or auth_result.get("token")
            if not raw_token:
                return IntegrationResult(
                    success=False,
                    errors=["msfrpc authentication did not return a session token"],
                )
            token = raw_token.decode() if isinstance(raw_token, bytes) else str(raw_token)

            if action == "list_sessions":
                sessions = await _rpc_call({"method": "session.list", "token": token})
                return IntegrationResult(
                    success=True,
                    data={"sessions": sessions},
                    message=f"Found {len(sessions)} active sessions" if sessions else "No active sessions",
                )

            if action == "list_workspaces":
                workspaces = await _rpc_call({"method": "db.workspaces", "token": token})
                return IntegrationResult(
                    success=True,
                    data={"workspaces": workspaces},
                    message="Workspaces listed",
                )

            if action in ("exploit", "post_exploit"):
                module = params.get("module", "")
                payload = params.get("payload", "")
                target = params.get("target", "")
                lhost = params.get("lhost", "")
                lport = params.get("lport", "")

                opts = {
                    "PAYLOAD": payload,
                    "RHOSTS": target,
                    "LHOST": lhost,
                    "LPORT": lport,
                }
                result = await _rpc_call(
                    {
                        "method": "module.execute",
                        "token": token,
                        "module_type": "exploit" if action == "exploit" else "post",
                        "module_name": module,
                        "options": opts,
                    },
                    read_timeout=30.0,
                )
                return IntegrationResult(
                    success=True,
                    data={"result": result},
                    message=f"Executed {action} on {module}" if result.get(b"result") == b"success"
                           else f"{action} failed on {module}",
                )

            return IntegrationResult(
                success=False,
                errors=[f"Unknown action: {action}"],
            )

        except Exception as e:
            return IntegrationResult(
                success=False,
                errors=[f"Metasploit RPC error: {e}"],
            )
        finally:
            writer.close()
            await writer.wait_closed()

    async def _do_health_check(self) -> IntegrationResult:
        """Ping msfrpc via core.version."""
        try:
            import msgpack
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=5,
            )
            req = msgpack.packb({"method": "core.version"})
            writer.write(req)
            await writer.drain()
            resp = await asyncio.wait_for(reader.readexactly(4), timeout=5)
            resp_size = int.from_bytes(resp, "big")
            if resp_size <= 0 or resp_size > 16 * 1024 * 1024:
                raise ValueError(f"Invalid msfrpc response frame size: {resp_size}")
            resp_data = await asyncio.wait_for(reader.readexactly(resp_size), timeout=10)
            version = msgpack.unpackb(resp_data, strict_map_key=False)
            writer.close()
            await writer.wait_closed()
            ver = version.get(b"version", b"").decode() if isinstance(version.get(b"version"), bytes) else version.get("version", "unknown")
            return IntegrationResult(
                success=True,
                message=f"Metasploit connected (version: {ver})",
            )
        except ImportError:
            return IntegrationResult(
                success=False,
                errors=["msgpack library not installed — run: pip install msgpack"],
            )
        except Exception as e:
            return IntegrationResult(
                success=False,
                errors=[f"Metasploit health check failed: {e}"],
            )

    async def _health_check_impl(self) -> Dict[str, Any]:
        result = await self._do_health_check()
        return {
            "status": "healthy" if result.success else "error",
            "message": result.message or "; ".join(result.errors),
        }


# ======================================================================
# SliverC2Tool — gRPC (requires protobuf stubs + mTLS)
# ======================================================================


class SliverC2Tool(BaseIntegrationTool):
    """Sliver C2 framework integration via gRPC.

    Requires a running Sliver server operator endpoint with mTLS certs.
    The protobuf stubs must be generated from Sliver's protobuf/ directory
    and placed in the Python path.
    """

    TOOL_TYPE = ToolType.C2
    SUPPORTED_ACTIONS = [
        "generate_implant", "list_beacons", "interact",
        "execute_assembly", "health_check",
    ]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(self, host: str = "127.0.0.1", port: int = 31337,
                 cert_path: str = "", key_path: str = "", ca_path: str = "") -> None:
        metadata = ToolMetadata(
            name="sliver_c2",
            description="Sliver C2 — implant generation, beacon management, operators (gRPC)",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.CERTIFICATE,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["red_team", "c2", "sliver"],
            config={"host": host, "port": port},
        )
        super().__init__(metadata)
        self._host = host
        self._port = port
        self._cert_path = cert_path
        self._key_path = key_path
        self._ca_path = ca_path
        import importlib.util

        has_stubs = importlib.util.find_spec("sliver_pb2") is not None
        has_mtls = bool(cert_path and key_path and ca_path)
        self._config_ok = bool(host and port and has_mtls and has_stubs)
        if not has_stubs:
            self._config_message = "Sliver C2 disabled — protobuf stubs (sliver_pb2) are not generated/installed"
        elif not has_mtls:
            self._config_message = "Sliver C2 not configured — set SLIVER_CERT_PATH, SLIVER_KEY_PATH, SLIVER_CA_PATH"
        else:
            self._config_message = "Sliver C2 configured (mTLS gRPC)"

    async def initialize(self) -> None:
        if self._config_ok:
            logger.info("Sliver C2 tool configured (gRPC)")

    async def _ensure_grpc_channel(self):
        """Lazy-create a gRPC channel (mTLS if certs provided, otherwise insecure)."""
        import grpc
        if self._cert_path and self._key_path and self._ca_path:
            with open(self._cert_path, "rb") as f:
                cert_chain = f.read()
            with open(self._key_path, "rb") as f:
                private_key = f.read()
            with open(self._ca_path, "rb") as f:
                ca_cert = f.read()
            credentials = grpc.ssl_channel_credentials(
                root_certificates=ca_cert,
                private_key=private_key,
                certificate_chain=cert_chain,
            )
            return grpc.aio.secure_channel(f"{self._host}:{self._port}", credentials)
        return grpc.aio.insecure_channel(f"{self._host}:{self._port}")

    async def _fetch_impl(self, action: str, params: Dict[str, Any]) -> IntegrationResult:
        if action == "health_check":
            return await self._do_health_check()

        # Sliver C2 integration is on the roadmap but not yet implemented.
        # The protobuf stubs must be generated from Sliver's protobuf/
        # directory before the gRPC calls below can work.
        #   https://github.com/BishopFox/sliver
        return IntegrationResult(
            success=False,
            errors=["Sliver C2 integration is not yet implemented. It is on the roadmap."],
        )

        # === Once protobuf stubs exist, this pattern is used: ===
        # import sliver_pb2
        # import sliver_pb2_grpc
        # channel = await self._ensure_grpc_channel()
        # stub = sliver_pb2_grpc.SliverRPCStub(channel)
        #
        # if action == "generate_implant":
        #     req = sliver_pb2.GenerateReq(...)
        #     resp = await stub.Generate(req)
        #     ...
        # elif action == "list_beacons":
        #     resp = await stub.Beacons(sliver_pb2.BeaconsReq())
        #     ...

    async def _do_health_check(self) -> IntegrationResult:
        try:
            import grpc
            channel = await self._ensure_grpc_channel()
            try:
                await channel.connect()
                return IntegrationResult(
                    success=True,
                    message=f"Sliver C2 reachable at {self._host}:{self._port}",
                )
            finally:
                await channel.close()
        except ImportError:
            return IntegrationResult(
                success=False,
                errors=["grpc library not installed — run: pip install grpcio"],
            )
        except Exception as e:
            return IntegrationResult(
                success=False,
                errors=[f"Sliver health check failed: {e}"],
            )

    async def _health_check_impl(self) -> Dict[str, Any]:
        result = await self._do_health_check()
        return {
            "status": "healthy" if result.success else "error",
            "message": result.message or "; ".join(result.errors),
        }


# ======================================================================
# GophishTool — REST API
# ======================================================================


class GophishTool(BaseIntegrationTool):
    """Gophish phishing campaign management via REST API.

    Requires a running Gophish server with API access enabled.
    API docs: https://docs.getgophish.com/api-documentation/
    """

    TOOL_TYPE = ToolType.PHISHING
    SUPPORTED_ACTIONS = [
        "create_campaign", "launch_campaign", "campaign_results",
        "create_template", "create_sending_profile", "health_check",
    ]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(self, host: str = "127.0.0.1", port: int = 3333, api_key: str = "") -> None:
        metadata = ToolMetadata(
            name="gophish",
            description="Gophish — phishing campaign management (REST API)",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.API_KEY,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["red_team", "phishing", "gophish"],
            config={"host": host, "port": port},
        )
        super().__init__(metadata)
        self._base_url = f"https://{host}:{port}/api"
        self._api_key = api_key
        self._config_ok = bool(host and api_key)
        self._config_message = "Gophish not configured — set GOPHISH_HOST and GOPHISH_API_KEY"

    async def initialize(self) -> None:
        if self._config_ok:
            logger.info("Gophish tool configured")

    async def _fetch_impl(self, action: str, params: Dict[str, Any]) -> IntegrationResult:
        client = await self._get_client()
        headers = {
            "Content-Type": "application/json",
            "Authorization": self._api_key,
        }

        if action == "health_check":
            response = await client.get(f"{self._base_url}/health/", headers=headers)
            response.raise_for_status()
            return IntegrationResult(
                success=True,
                message="Gophish API reachable",
            )

        if action == "create_template":
            response = await client.post(
                f"{self._base_url}/templates/",
                headers=headers,
                json={
                    "name": params.get("name", ""),
                    "subject": params.get("subject", ""),
                    "text": params.get("text", ""),
                    "html": params.get("html", ""),
                },
            )
            response.raise_for_status()
            data = response.json()
            return IntegrationResult(
                success=True,
                data={"template_id": data.get("id")},
                message=f"Template '{params.get('name', '')}' created",
            )

        if action == "create_sending_profile":
            response = await client.post(
                f"{self._base_url}/sending_profiles/",
                headers=headers,
                json={
                    "name": params.get("name", ""),
                    "interface_type": "SMTP",
                    "smtp": {
                        "host": params.get("smtp_host", ""),
                        "port": params.get("smtp_port", 587),
                        "username": params.get("smtp_username", ""),
                        "password": params.get("smtp_password", ""),
                        "from_address": params.get("from_address", ""),
                    },
                },
            )
            response.raise_for_status()
            data = response.json()
            return IntegrationResult(
                success=True,
                data={"profile_id": data.get("id")},
                message=f"Sending profile '{params.get('name', '')}' created",
            )

        if action == "create_campaign":
            response = await client.post(
                f"{self._base_url}/campaigns/",
                headers=headers,
                json={
                    "name": params.get("name", ""),
                    "template_id": params.get("template_id", 0),
                    "smtp_id": params.get("profile_id", 0),
                    "url": params.get("url", ""),
                    "groups": [
                        {"targets": [
                            {"email": t.get("email", ""), "first_name": t.get("first_name", ""),
                             "last_name": t.get("last_name", "")}
                            for t in params.get("targets", [])
                        ]}
                    ],
                },
            )
            response.raise_for_status()
            data = response.json()
            return IntegrationResult(
                success=True,
                data={"campaign_id": data.get("id"), "status": data.get("status")},
                message=f"Campaign '{params.get('name', '')}' created (ID: {data.get('id')})",
            )

        if action == "launch_campaign":
            campaign_id = params.get("campaign_id", 0)
            response = await client.get(
                f"{self._base_url}/campaigns/{campaign_id}/",
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
            return IntegrationResult(
                success=True,
                data={"campaign_id": campaign_id, "status": data.get("status")},
                message=f"Campaign {campaign_id} status: {data.get('status', 'unknown')}",
            )

        if action == "campaign_results":
            campaign_id = params.get("campaign_id", 0)
            response = await client.get(
                f"{self._base_url}/campaigns/{campaign_id}/",
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
            results = data.get("results", [])
            sent = sum(1 for r in results if r.get("status") == "Sent")
            opened = sum(1 for r in results if r.get("status") == "Opened")
            clicked = sum(1 for r in results if r.get("status") == "Clicked")
            submitted = sum(1 for r in results if r.get("status") == "Data Submitted")
            return IntegrationResult(
                success=True,
                data={
                    "campaign_id": campaign_id,
                    "total": len(results),
                    "sent": sent,
                    "opened": opened,
                    "clicked": clicked,
                    "submitted": submitted,
                    "status": data.get("status"),
                    "results": results,
                },
                message=f"Campaign {campaign_id}: {sent} sent, {opened} opened, {clicked} clicked, {submitted} submitted data",
            )

        return IntegrationResult(
            success=False,
            errors=[f"Unknown action: {action}"],
        )

    async def _health_check_impl(self) -> Dict[str, Any]:
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self._base_url}/health/",
                headers={"Authorization": self._api_key},
            )
            response.raise_for_status()
            return {"status": "healthy", "message": "Gophish API reachable"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
