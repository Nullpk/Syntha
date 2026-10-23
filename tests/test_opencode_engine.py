import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from nexus_ai.agent.opencode_engine import OpenCodeEngineClient, OpenCodeSession

@pytest.mark.asyncio
async def test_opencode_engine_client_create_session():
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:4096")
    
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "id": "ses_test123",
        "directory": "/tmp/test_workspace",
        "title": "Autonomous Task"
    }

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response
        session_data = await client.create_session("/tmp/test_workspace", title="Autonomous Task")
        
        assert session_data["id"] == "ses_test123"
        assert session_data["directory"] == "/tmp/test_workspace"
        mock_post.assert_called_once()

@pytest.mark.asyncio
async def test_opencode_engine_client_send_prompt():
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:4096")
    session = OpenCodeSession(id="ses_test123", workspace_root="/tmp/test_workspace")

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "reply": "Fixed bug in math_lib.py",
        "status": "completed",
        "steps_taken": 3
    }

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response
        result = await client.send_prompt(
            session_id=session.id,
            instruction="Fix assertion failure in test_add",
            model_provider="ollama",
            model_id="qwen2.5-coder:latest"
        )
        assert result["status"] == "completed"
        assert "math_lib.py" in result["reply"]

@pytest.mark.asyncio
async def test_opencode_engine_client_get_diff():
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:4096")
    session = OpenCodeSession(id="ses_test123", workspace_root="/tmp/test_workspace")

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = [
        {"file": "math_lib.py", "patch": "+ def add(a, b): return a + b\n- def add(a, b): return a - b"}
    ]

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response
        diffs = await client.get_session_diff(session.id)
        assert len(diffs) == 1
        assert diffs[0]["file"] == "math_lib.py"

@pytest.mark.asyncio
async def test_opencode_engine_client_health():
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:4096")
    mock_response = MagicMock()
    mock_response.status_code = 200

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response
        health = await client.check_health()
        assert health["online"] is True
        assert health["status_code"] == 200
