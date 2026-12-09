import asyncio
import json
import uuid
import shutil
import os
import sys
from typing import Dict, Any, List

class StdioMCPClient:
    def __init__(self, command: str, args: List[str]):
        self.raw_command = command
        # On Windows, resolve full executable path (e.g., npx -> npx.cmd)
        resolved = shutil.which(command)
        self.command = resolved if resolved else command
        self.args = args or []
        self.process = None
        self._pending_requests: Dict[str, asyncio.Future] = {}
        self._write_lock = asyncio.Lock()
        self._stdout_task = None
        self._stderr_task = None
        self.last_error = ""

    async def start(self):
        try:
            self.process = await asyncio.create_subprocess_exec(
                self.command, *self.args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
        except Exception as e:
            raise RuntimeError(f"Failed to start MCP process '{self.raw_command}': {e}")

        self._stdout_task = asyncio.create_task(self._read_stdout())
        self._stderr_task = asyncio.create_task(self._read_stderr())

        # Initialize handshake with timeout
        try:
            init_res = await self.request("initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "nexus-ai", "version": "0.1.0"}
            }, timeout=25.0)
            await self.notify("notifications/initialized", {})
            return init_res
        except Exception as e:
            await self.stop()
            raise RuntimeError(f"MCP Handshake failed for '{self.raw_command}': {e} | Last stderr: {self.last_error}")

    async def _read_stdout(self):
        try:
            while self.process and self.process.stdout:
                line = await self.process.stdout.readline()
                if not line:
                    break
                try:
                    text = line.decode(errors="replace").strip()
                    if not text:
                        continue
                    msg = json.loads(text)
                    if "id" in msg and msg["id"] in self._pending_requests:
                        future = self._pending_requests.pop(msg["id"])
                        if not future.done():
                            if "error" in msg:
                                future.set_exception(Exception(str(msg["error"])))
                            else:
                                future.set_result(msg.get("result"))
                except json.JSONDecodeError:
                    # Non-JSON output (e.g. startup banner or log)
                    pass
        except Exception as e:
            print(f"[MCP {self.raw_command}] stdout read exception: {e}")
        finally:
            # Drain any remaining pending requests
            for req_id, future in list(self._pending_requests.items()):
                if not future.done():
                    future.set_exception(RuntimeError(f"Process terminated: {self.last_error or 'closed'}"))
            self._pending_requests.clear()

    async def _read_stderr(self):
        try:
            while self.process and self.process.stderr:
                line = await self.process.stderr.readline()
                if not line:
                    break
                text = line.decode(errors="replace").strip()
                if text:
                    self.last_error = text
                    print(f"[MCP {self.raw_command} stderr]: {text}")
        except Exception:
            pass

    async def request(self, method: str, params: dict = None, timeout: float = 20.0) -> Any:
        if not self.process or self.process.returncode is not None:
            raise RuntimeError(f"MCP server '{self.raw_command}' is not running.")

        msg_id = str(uuid.uuid4())
        msg = {
            "jsonrpc": "2.0",
            "id": msg_id,
            "method": method,
            "params": params or {}
        }
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        self._pending_requests[msg_id] = future
        
        payload = (json.dumps(msg) + "\n").encode()
        async with self._write_lock:
            self.process.stdin.write(payload)
            await self.process.stdin.drain()
        
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending_requests.pop(msg_id, None)
            raise TimeoutError(f"MCP request '{method}' timed out after {timeout}s.")

    async def notify(self, method: str, params: dict = None):
        if not self.process or self.process.returncode is not None:
            return
        msg = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {}
        }
        try:
            self.process.stdin.write((json.dumps(msg) + "\n").encode())
            await self.process.stdin.drain()
        except Exception:
            pass

    async def stop(self):
        if self._stdout_task:
            self._stdout_task.cancel()
        if self._stderr_task:
            self._stderr_task.cancel()
        if self.process:
            try:
                self.process.terminate()
                await asyncio.wait_for(self.process.wait(), timeout=3.0)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
        self.process = None

    @property
    def is_connected(self) -> bool:
        return self.process is not None and self.process.returncode is None


class HttpMCPClient:
    """
    Remote Streamable-HTTP / JSON-RPC MCP client.
    Supports standard application/json and text/event-stream responses,
    custom Authorization/API headers, and Mcp-Session-Id tracking.
    """
    def __init__(self, url: str, headers: Dict[str, str] = None):
        self.url = (url or "").strip()
        self.headers = dict(headers or {})
        self.raw_command = self.url
        self.args: List[str] = []
        self.process = None  # Compatibility attribute
        self._connected = False
        self._session_id = None
        self._client = None
        self.last_error = ""

    @property
    def is_connected(self) -> bool:
        return self._connected

    def _build_headers(self) -> Dict[str, str]:
        hdrs = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **self.headers,
        }
        if self._session_id:
            hdrs["Mcp-Session-Id"] = self._session_id
        return hdrs

    def _parse_response_payload(self, resp, expected_id: str) -> Any:
        content_type = (resp.headers.get("content-type") or "").lower()
        session_hdr = resp.headers.get("mcp-session-id")
        if session_hdr:
            self._session_id = session_hdr

        if "text/event-stream" in content_type:
            last_obj = None
            for line in resp.text.splitlines():
                line = line.strip()
                if line.startswith("data:"):
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        obj = json.loads(raw)
                        last_obj = obj
                        if str(obj.get("id")) == str(expected_id):
                            return obj
                    except Exception:
                        continue
            if last_obj is not None:
                return last_obj
            raise RuntimeError("Empty SSE response from remote MCP server.")

        return resp.json()

    async def start(self):
        import httpx
        if not self.url.startswith(("http://", "https://")):
            raise ValueError(f"Invalid remote MCP URL '{self.url}'. Must start with http:// or https://.")
        self._client = httpx.AsyncClient(timeout=30.0, follow_redirects=True)
        try:
            init_res = await self.request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "nexus-ai", "version": "0.1.0"},
                },
                timeout=20.0,
            )
            self._connected = True
            await self.notify("notifications/initialized", {})
            return init_res
        except Exception as e:
            self.last_error = str(e)
            await self.stop()
            raise RuntimeError(f"Remote MCP initialization failed for '{self.url}': {e}")

    async def request(self, method: str, params: dict = None, timeout: float = 30.0):
        if self._client is None:
            raise RuntimeError("Remote HTTP MCP client is not started.")

        msg_id = str(uuid.uuid4())
        payload = {
            "jsonrpc": "2.0",
            "id": msg_id,
            "method": method,
            "params": params or {},
        }
        resp = await self._client.post(
            self.url,
            json=payload,
            headers=self._build_headers(),
            timeout=timeout,
        )
        if resp.status_code >= 400:
            self.last_error = f"HTTP {resp.status_code}: {resp.text[:300]}"
            raise RuntimeError(f"Remote MCP server returned HTTP {resp.status_code}: {resp.text[:300]}")

        data = self._parse_response_payload(resp, msg_id)
        if isinstance(data, dict) and "error" in data and data["error"] is not None:
            err = data["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            self.last_error = msg
            raise RuntimeError(f"MCP error: {msg}")
        return data.get("result") if isinstance(data, dict) else data

    async def notify(self, method: str, params: dict = None):
        if self._client is None:
            return
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
        }
        try:
            await self._client.post(
                self.url,
                json=payload,
                headers=self._build_headers(),
                timeout=10.0,
            )
        except Exception:
            pass

    async def stop(self):
        self._connected = False
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
            self._client = None
