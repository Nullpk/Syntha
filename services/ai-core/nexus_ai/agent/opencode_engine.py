import os
import json
import asyncio
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import httpx

logger = logging.getLogger('nexus.agent.opencode')

class OpenCodeSession(BaseModel):
    id: str
    workspace_root: str
    status: str = 'active'
    model_provider: str = 'ollama'
    model_id: str = 'qwen2.5-coder'
    created_at: float = Field(default_factory=lambda: 0.0)

class OpenCodeEngineClient:
    """
    Autonomous Coding Agent Engine Client.
    Integrates with OpenCode headless server (opencode serve on port 4096)
    supporting true autonomous sessions, repository workspace binding,
    file diff inspection, prompt execution, and live event monitoring.
    """
    def __init__(self, base_url: Optional[str] = None, timeout: float = 60.0):
        self.base_url = (base_url or os.getenv('OPENCODE_SERVER_URL', 'http://127.0.0.1:4096')).rstrip('/')
        self.timeout = timeout
        self.username = os.getenv('OPENCODE_SERVER_USERNAME', 'opencode')
        self.password = os.getenv('OPENCODE_SERVER_PASSWORD', '')

    def _get_auth(self) -> Optional[httpx.BasicAuth]:
        if self.password:
            return httpx.BasicAuth(self.username, self.password)
        return None

    async def check_health(self) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0, auth=self._get_auth()) as client:
                res = await client.get(f'{self.base_url}/doc')
                return {'online': res.status_code in (200, 401), 'status_code': res.status_code}
        except Exception as e:
            return {'online': False, 'error': str(e)}

    async def list_sessions(self) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            res = await client.get(f'{self.base_url}/api/session')
            if res.status_code == 200:
                data = res.json()
                return data if isinstance(data, list) else data.get('sessions', [])
            raise RuntimeError(f'OpenCode server failed to list sessions: {res.status_code} {res.text}')


    async def create_session(self, workspace_root: str, title: Optional[str] = None) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            payload = {
                'directory': workspace_root,
                'title': title or f'Nexus Task: {os.path.basename(workspace_root)}'
            }
            res = await client.post(f'{self.base_url}/api/session', json=payload)
            if res.status_code in (200, 201):
                return res.json()
            raise RuntimeError(f'OpenCode server failed to create session: {res.status_code} {res.text}')

    async def send_prompt(
        self,
        session_id: str,
        instruction: str,
        model_provider: str = 'ollama',
        model_id: str = 'qwen2.5-coder',
        agent: str = 'coder'
    ) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            payload = {
                'text': instruction,
                'agent': agent,
                'model': {
                    'providerID': model_provider,
                    'modelID': model_id
                }
            }
            res = await client.post(f'{self.base_url}/api/session/{session_id}/message', json=payload)
            if res.status_code in (200, 201):
                return res.json()
            raise RuntimeError(f'OpenCode execution error on session {session_id}: {res.status_code} {res.text}')


    async def get_session_diff(self, session_id: str) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._get_auth()) as client:
            res = await client.get(f'{self.base_url}/api/session/{session_id}/diff')
            if res.status_code == 200:
                data = res.json()
                return data if isinstance(data, list) else data.get('diffs', [])
            raise RuntimeError(f'OpenCode failed to get session diff: {res.status_code} {res.text}')
