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
