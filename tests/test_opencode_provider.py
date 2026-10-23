import pytest
from nexus_ai.providers.opencode_provider import OpenCodeProvider
from nexus_ai.providers.base import ChatRequest, ChatMessage

@pytest.mark.asyncio
async def test_opencode_provider_metadata():
    provider = OpenCodeProvider()
    assert provider.id == "opencode"
    assert "OpenCode" in provider.name
    assert provider.supports_tools() is True

@pytest.mark.asyncio
async def test_opencode_provider_list_models():
    provider = OpenCodeProvider()
    models = await provider.list_models()
    assert len(models) >= 2
    assert any("coder" in m["id"] for m in models)

@pytest.mark.asyncio
async def test_opencode_provider_offline_fail_closed():
    provider = OpenCodeProvider(base_url="http://127.0.0.1:40999/v1")
    req = ChatRequest(
        model="qwen2.5-coder:latest",
        messages=[ChatMessage(role="user", content="def test(): pass")]
    )
    with pytest.raises(RuntimeError, match="OpenCode provider unreachable or execution failed"):
        await provider.chat(req)
