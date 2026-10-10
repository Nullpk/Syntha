import asyncio
import json
import uuid
from typing import Dict, Any, List

class StdioMCPClient:
    def __init__(self, command: str, args: List[str]):
        self.command = command
        self.args = args
        self.process = None
        self._pending_requests = {}
        self._loop_task = None

    async def start(self):
        self.process = await asyncio.create_subprocess_exec(
            self.command, *self.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        self._loop_task = asyncio.create_task(self._read_stdout())
        # initialize
        await self.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "nexus-ai", "version": "0.1.0"}
        })
        await self.notify("notifications/initialized", {})

    async def _read_stdout(self):
        while True:
            line = await self.process.stdout.readline()
            if not line:
                break
            try:
                msg = json.loads(line.decode().strip())
                if "id" in msg and msg["id"] in self._pending_requests:
                    future = self._pending_requests.pop(msg["id"])
                    if not future.done():
                        if "error" in msg:
                            future.set_exception(Exception(msg["error"]))
                        else:
                            future.set_result(msg.get("result"))
            except Exception as e:
                print("MCP parsing error:", e)

    async def request(self, method: str, params: dict = None) -> Any:
        msg_id = str(uuid.uuid4())
        msg = {
            "jsonrpc": "2.0",
            "id": msg_id,
            "method": method,
            "params": params or {}
        }
        future = asyncio.get_event_loop().create_future()
        self._pending_requests[msg_id] = future
        
        self.process.stdin.write((json.dumps(msg) + "\n").encode())
        await self.process.stdin.drain()
        
        return await future

    async def notify(self, method: str, params: dict = None):
        msg = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {}
        }
        self.process.stdin.write((json.dumps(msg) + "\n").encode())
        await self.process.stdin.drain()

    async def stop(self):
        if self._loop_task:
            self._loop_task.cancel()
        if self.process:
            self.process.terminate()
            await self.process.wait()
