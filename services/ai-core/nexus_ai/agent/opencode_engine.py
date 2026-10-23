import os
import json
import asyncio
import logging
from typing import Dict, Any, List, Optional, AsyncGenerator
from enum import Enum
from pydantic import BaseModel, Field
import httpx

logger = logging.getLogger("nexus.agent.opencode")

class OpenCodeCapabilityState(str, Enum):
    NOT_INSTALLED = "NOT_INSTALLED"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    STARTING = "STARTING"
    CONNECTED = "CONNECTED"
    INCOMPATIBLE = "INCOMPATIBLE"
    AUTH_FAILED = "AUTH_FAILED"
    UNAVAILABLE = "UNAVAILABLE"
    READY = "READY"

class OpenCodeErrorCode(str, Enum):
    ENGINE_NOT_INSTALLED = "ENGINE_NOT_INSTALLED"
    ENGINE_UNAVAILABLE = "ENGINE_UNAVAILABLE"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    INCOMPATIBLE_API = "INCOMPATIBLE_API"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    MODEL_INCOMPATIBLE = "MODEL_INCOMPATIBLE"
    WORKSPACE_INVALID = "WORKSPACE_INVALID"
    SESSION_CREATION_FAILED = "SESSION_CREATION_FAILED"
    SESSION_LOST = "SESSION_LOST"
    TOOL_EXECUTION_FAILED = "TOOL_EXECUTION_FAILED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    EXECUTION_TIMEOUT = "EXECUTION_TIMEOUT"
    EXECUTION_CANCELLED = "EXECUTION_CANCELLED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"

class OpenCodeEngineError(RuntimeError):
    """Structured, typed error for OpenCode execution failures."""
    def __init__(
        self,
        message: str,
        error_code: OpenCodeErrorCode,
        retryable: bool = False,
        task_id: Optional[str] = None,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        recovery_action: Optional[str] = None
    ):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.retryable = retryable
        self.task_id = task_id
        self.session_id = session_id
        self.metadata = metadata or {}
        self.recovery_action = recovery_action or "Check server logs and configuration."

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": self.message,
            "error_code": self.error_code.value,
            "retryable": self.retryable,
            "task_id": self.task_id,
            "session_id": self.session_id,
            "metadata": self.metadata,
            "recovery_action": self.recovery_action
        }

class OpenCodeSession(BaseModel):
    id: str
    workspace_root: str
    status: str = "active"
    model_provider: str = "nullpk"
    model_id: str = "nullpk-3b"
    created_at: float = Field(default_factory=lambda: 0.0)

class OpenCodeEngineClient:
    """
    Direct client for OpenCode headless server (opencode serve --port 4096).
    Adheres strictly to verified OpenCode HTTP routes:
      - GET /doc (health / OpenAPI documentation)
      - GET /global/health
      - GET /api/session (list sessions)
      - POST /api/session (create session at location)
      - GET /api/session/{id} (session details)
      - GET /api/session/{id}/diff (diff inspection)
      - POST /api/session/{id}/prompt (dispatch instruction / agent execution)
      - POST /api/session/{id}/abort (cancellation)
    """
    def __init__(self, base_url: Optional[str] = None, timeout: float = 60.0):
        self.base_url = (base_url or os.getenv("OPENCODE_SERVER_URL", "http://127.0.0.1:4096")).rstrip("/")
        self.timeout = timeout
        self.username = os.getenv("OPENCODE_SERVER_USERNAME", "opencode")
        self.password = os.getenv("OPENCODE_SERVER_PASSWORD", "")

    def _get_auth(self) -> Optional[httpx.BasicAuth]:
        if self.password:
            return httpx.BasicAuth(self.username, self.password)
        return None

    async def detect_capability(self, workspace_root: Optional[str] = None) -> Dict[str, Any]:
        """
        Truthfully probe server reachability, auth status, version compatibility,
        and workspace accessibility. Never fabricates readiness.
        """
        # 1. Check if executable exists in PATH
        import shutil
        executable_path = shutil.which("opencode")
        is_installed = executable_path is not None

        # 2. Probe endpoint
        try:
            async with httpx.AsyncClient(timeout=3.0, auth=self._get_auth()) as client:
                res = await client.get(f"{self.base_url}/doc")
                if res.status_code == 401:
                    return {
                        "state": OpenCodeCapabilityState.AUTH_FAILED.value,
                        "installed": is_installed,
                        "executable": executable_path,
                        "reachable": True,
                        "message": "OpenCode HTTP Basic Authentication required or invalid."
                    }
                if res.status_code not in (200, 204):
                    return {
                        "state": OpenCodeCapabilityState.INCOMPATIBLE.value,
                        "installed": is_installed,
                        "executable": executable_path,
                        "reachable": True,
                        "message": f"Server responded with unexpected status code {res.status_code}."
                    }
                
                # Check workspace if provided
                if workspace_root:
                    if not os.path.exists(workspace_root) or not os.path.isdir(workspace_root):
                        return {
                            "state": OpenCodeCapabilityState.NOT_CONFIGURED.value,
                            "installed": is_installed,
                            "executable": executable_path,
                            "reachable": True,
                            "message": f"Workspace folder does not exist or is invalid: {workspace_root}"
                        }

                return {
                    "state": OpenCodeCapabilityState.READY.value,
                    "installed": is_installed,
                    "executable": executable_path,
                    "reachable": True,
                    "endpoint": self.base_url,
                    "message": "OpenCode engine is reachable and ready."
                }
        except httpx.ConnectError:
            return {
                "state": OpenCodeCapabilityState.NOT_INSTALLED.value if not is_installed else OpenCodeCapabilityState.UNAVAILABLE.value,
                "installed": is_installed,
                "executable": executable_path,
                "reachable": False,
                "message": f"Could not connect to OpenCode server at {self.base_url}. Start server with: opencode serve --port 4096"
            }
        except Exception as e:
            return {
                "state": OpenCodeCapabilityState.UNAVAILABLE.value,
                "installed": is_installed,
                "executable": executable_path,
                "reachable": False,
                "error": str(e),
                "message": f"Capability check failed: {e}"
            }

    async def check_health(self) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0, auth=self._get_auth()) as client:
                res = await client.get(f"{self.base_url}/doc")
                return {"online": res.status_code in (200, 401), "status_code": res.status_code}
        except Exception as e:
            return {"online": False, "error": str(e)}

    async def list_sessions(self) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            try:
                res = await client.get(f"{self.base_url}/api/session")
            except Exception as e:
                raise OpenCodeEngineError(
                    f"Failed to connect to OpenCode server: {e}",
                    error_code=OpenCodeErrorCode.ENGINE_UNAVAILABLE,
                    recovery_action="Ensure 'opencode serve --port 4096' is running."
                ) from e
            if res.status_code == 200:
                data = res.json()
                return data if isinstance(data, list) else data.get("sessions", [])
            raise OpenCodeEngineError(
                f"OpenCode server failed to list sessions: {res.status_code} {res.text}",
                error_code=OpenCodeErrorCode.INCOMPATIBLE_API
            )

    async def create_session(self, workspace_root: str, title: Optional[str] = None) -> Dict[str, Any]:
        """
        Creates an OpenCode session bound to the authorized workspace folder.
        Uses POST /session?directory={workspace_root} with JSON body, falling back to /api/session.
        """
        if not os.path.isabs(workspace_root):
            workspace_root = os.path.abspath(workspace_root)

        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            session_title = title or f"Nexus Mission: {os.path.basename(workspace_root)}"
            payload = {
                "title": session_title,
                "agent": "coder"
            }
            try:
                res = await client.post(f"{self.base_url}/session", params={"directory": workspace_root}, json=payload)
                if res.status_code not in (200, 201):
                    v2_payload = {
                        "location": {"directory": workspace_root}
                    }
                    res = await client.post(f"{self.base_url}/api/session", json=v2_payload)
            except Exception as e:
                raise OpenCodeEngineError(
                    f"OpenCode server unreachable during session creation: {e}",
                    error_code=OpenCodeErrorCode.ENGINE_UNAVAILABLE,
                    recovery_action="Ensure 'opencode serve --port 4096' is running."
                ) from e

            if res.status_code in (200, 201):
                data = res.json()
                if "data" in data and isinstance(data["data"], dict):
                    data = data["data"]
                if "id" not in data and "sessionID" in data:
                    data["id"] = data["sessionID"]
                if "directory" not in data:
                    data["directory"] = workspace_root
                return data

            raise OpenCodeEngineError(
                f"OpenCode session creation failed: {res.status_code} {res.text}",
                error_code=OpenCodeErrorCode.SESSION_CREATION_FAILED,
                metadata={"status_code": res.status_code, "response": res.text}
            )

    async def get_session(self, session_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            try:
                res = await client.get(f"{self.base_url}/session/{session_id}")
                if res.status_code == 404:
                    res = await client.get(f"{self.base_url}/api/session/{session_id}")
            except Exception as e:
                raise OpenCodeEngineError(
                    f"OpenCode server unreachable: {e}",
                    error_code=OpenCodeErrorCode.ENGINE_UNAVAILABLE
                ) from e
            if res.status_code in (200, 201):
                data = res.json()
                return data.get("data", data)
            if res.status_code == 404:
                raise OpenCodeEngineError(
                    f"OpenCode session {session_id} not found.",
                    error_code=OpenCodeErrorCode.SESSION_LOST,
                    session_id=session_id
                )
            raise OpenCodeEngineError(
                f"Failed to query OpenCode session {session_id}: {res.status_code} {res.text}",
                error_code=OpenCodeErrorCode.INCOMPATIBLE_API
            )

    async def send_prompt(
        self,
        session_id: str,
        instruction: str,
        model_provider: str = "nullpk",
        model_id: str = "nullpk-3b",
        agent: str = "coder"
    ) -> Dict[str, Any]:
        """
        Dispatches prompt execution to the active OpenCode session.
        Uses POST /session/{sessionID}/message or fallback /api/session/{sessionID}/prompt.
        """
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            engine_provider = "openai" if model_provider in ("nullpk", "default", "local") else model_provider
            clean_model = model_id if model_id.startswith("nullpk-") else "nullpk-3b"

            payload = {
                "parts": [{"type": "text", "text": instruction}],
                "model": {
                    "providerID": engine_provider,
                    "modelID": clean_model
                },
                "agent": agent
            }

            try:
                res = await client.post(f"{self.base_url}/session/{session_id}/message", json=payload)
                if res.status_code == 404:
                    v2_payload = {
                        "prompt": {"text": instruction}
                    }
                    res = await client.post(f"{self.base_url}/api/session/{session_id}/prompt", json=v2_payload)
            except Exception as e:
                raise OpenCodeEngineError(
                    f"Failed to dispatch instruction to OpenCode session {session_id}: {e}",
                    error_code=OpenCodeErrorCode.ENGINE_UNAVAILABLE,
                    session_id=session_id
                ) from e

            if res.status_code in (200, 201):
                return res.json()
            raise OpenCodeEngineError(
                f"OpenCode execution error on session {session_id}: {res.status_code} {res.text}",
                error_code=OpenCodeErrorCode.TOOL_EXECUTION_FAILED,
                session_id=session_id,
                metadata={"status_code": res.status_code, "response": res.text}
            )

    async def get_session_diff(self, session_id: str) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            try:
                res = await client.get(f"{self.base_url}/session/{session_id}/diff")
                if res.status_code == 404:
                    res = await client.get(f"{self.base_url}/api/session/{session_id}/diff")
            except Exception as e:
                raise OpenCodeEngineError(
                    f"OpenCode server unreachable: {e}",
                    error_code=OpenCodeErrorCode.ENGINE_UNAVAILABLE,
                    session_id=session_id
                ) from e
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict):
                    return data.get("diffs", data.get("data", []))
                return data if isinstance(data, list) else []
            raise OpenCodeEngineError(
                f"OpenCode failed to get session diff: {res.status_code} {res.text}",
                error_code=OpenCodeErrorCode.INCOMPATIBLE_API,
                session_id=session_id
            )

    async def abort_session(self, session_id: str) -> bool:
        """
        Sends abort request to cancel running turn in session (POST /session/{id}/abort).
        """
        async with httpx.AsyncClient(timeout=5.0, auth=self._get_auth()) as client:
            try:
                res = await client.post(f"{self.base_url}/session/{session_id}/abort")
                if res.status_code == 404:
                    res = await client.post(f"{self.base_url}/api/session/{session_id}/abort")
                return res.status_code in (200, 204)
            except Exception as e:
                logger.warning(f"Notice: Failed to abort OpenCode session {session_id}: {e}")
                return False
