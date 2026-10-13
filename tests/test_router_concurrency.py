import os
import sys
import pytest
import asyncio
from typing import AsyncIterable

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core")))

from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse
from nexus_ai.agent.router import IntelligenceRouter
from nexus_ai.rag.store import VectorStore
from nexus_ai.mcp.manager import MCPManager
from nexus_ai.agent.memory import MemoryManager

class MockProvider(LLMProvider):
    def __init__(self, provider_id: str, delay: float = 0.05):
        self._id = provider_id
        self._delay = delay

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return f"Mock {self._id}"

    async def chat(self, request: ChatRequest) -> ChatResponse:
        await asyncio.sleep(self._delay)
        return ChatResponse(
            content=f"Response from {self._id}",
            model=self._id
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        yield f"Response from {self._id}"

    async def list_models(self):
        return []

    def supports_tools(self) -> bool:
        return True

@pytest.mark.asyncio
async def test_router_concurrent_isolation(tmp_path):
    vector_store = VectorStore(db_path=str(tmp_path / "vec"))
    mcp_manager = MCPManager(config_file=str(tmp_path / "mcp.json"))
    memory_manager = MemoryManager(db_path=str(tmp_path / "mem.db"))

    default_provider = MockProvider("default_provider")
    router = IntelligenceRouter(
        default_provider=default_provider,
        vector_store=vector_store,
        mcp_manager=mcp_manager,
        memory_manager=memory_manager
    )

    prov_a = MockProvider("provider_alpha", delay=0.1)
    prov_b = MockProvider("provider_beta", delay=0.02)

    # Launch concurrent requests with different providers
    task_a = asyncio.create_task(router.process_message(
        user_message="Hello Alpha",
        provider=prov_a,
        session_id="session_alpha"
    ))

    task_b = asyncio.create_task(router.process_message(
        user_message="Hello Beta",
        provider=prov_b,
        session_id="session_beta"
    ))

    res_a, res_b = await asyncio.gather(task_a, task_b)

    # Assert exact isolation: Alpha got Alpha, Beta got Beta
    assert res_a.model == "provider_alpha"
    assert "Response from provider_alpha" in res_a.content

    assert res_b.model == "provider_beta"
    assert "Response from provider_beta" in res_b.content

    # Assert shared router default was never mutated
    assert router.default_provider.id == "default_provider"
