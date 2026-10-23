import pytest
import json
import httpx
from fastapi.testclient import TestClient
from nexus_ai.main import app
from nexus_ai.security.auth import auth_manager

@pytest.fixture
def client():
    # Use TestClient with authenticated session token
    headers = {"Authorization": f"Bearer {auth_manager.token}"}
    return TestClient(app, headers=headers)


def test_v1_models_catalog(client):
    """Verifies that /v1/models returns authoritative Nullpk models with status."""
    res = client.get("/v1/models")
    assert res.status_code == 200
    data = res.json()
    assert data["object"] == "list"
    models = data["data"]
    assert len(models) >= 1
    model_ids = [m["id"] for m in models]
    assert "nullpk-3b" in model_ids
    m3b = next(m for m in models if m["id"] == "nullpk-3b")
    assert m3b["owned_by"] == "nullpk"
    assert m3b["status"]["installed"] is True
    assert m3b["status"]["available"] is True


def test_v1_chat_completions_simple(client):
    """Verifies non-tool chat completion returns standard stop finish reason."""
    payload = {
        "model": "nullpk-3b",
        "messages": [
            {"role": "user", "content": "Respond with the word 'HELLO' and nothing else."}
        ],
        "temperature": 0.1,
        "max_tokens": 10
    }
    res = client.post("/v1/chat/completions", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["object"] == "chat.completion"
    assert len(data["choices"]) == 1
    choice = data["choices"][0]
    assert choice["finish_reason"] == "stop"
    assert "content" in choice["message"]


def test_v1_chat_completions_structured_tool_calling(client):
    """
    Verifies that when assistant calls a tool, the bridge returns
    finish_reason='tool_calls' and valid OpenAI tool_call schema.
    """
    tools = [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read content of a workspace file",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Relative file path"}
                    },
                    "required": ["path"]
                }
            }
        }
    ]
    payload = {
        "model": "nullpk-3b",
        "messages": [
            {
                "role": "user",
                "content": "Please read calculator.py file using the available tool."
            }
        ],
        "tools": tools,
        "temperature": 0.1,
        "max_tokens": 100
    }
    res = client.post("/v1/chat/completions", json=payload)
    assert res.status_code == 200
    data = res.json()
    choice = data["choices"][0]
    # Check if tool was requested
    if choice["finish_reason"] == "tool_calls":
        tcs = choice["message"].get("tool_calls")
        assert tcs is not None and len(tcs) > 0
        tc = tcs[0]
        assert tc["type"] == "function"
        assert tc["function"]["name"] == "read_file"
        args = json.loads(tc["function"]["arguments"])
        assert "path" in args


def test_v1_chat_completions_streaming(client):
    """Verifies real Server-Sent Events (SSE) streaming format."""
    payload = {
        "model": "nullpk-3b",
        "messages": [
            {"role": "user", "content": "Say 1 2 3"}
        ],
        "stream": True,
        "temperature": 0.1,
        "max_tokens": 10
    }
    with client.stream("POST", "/v1/chat/completions", json=payload) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        lines = list(response.iter_lines())
        assert any(l.startswith("data: ") for l in lines)
        assert any("chat.completion.chunk" in l for l in lines)
        assert any("[DONE]" in l for l in lines)


def test_v1_anti_recursion_protection(client):
    """Asserts that requests claiming to originate from internal workers are rejected."""
    payload = {
        "model": "nullpk-3b",
        "messages": [{"role": "user", "content": "Hello"}]
    }
    res = client.post(
        "/v1/chat/completions",
        json=payload,
        headers={"X-Nexus-Source": "loopback-inference-worker"}
    )
    assert res.status_code == 400
    assert "recursive" in res.json()["detail"].lower()


def test_v1_missing_model_typed_error(client):
    """Asserts that querying a missing model returns 404 with typed ModelInferenceError JSON."""
    payload = {
        "model": "non-existent-model-xyz",
        "messages": [{"role": "user", "content": "Hello"}]
    }
    res = client.post("/v1/chat/completions", json=payload)
    assert res.status_code == 404
    data = res.json()
    assert "error" in data
    assert data["error"]["code"] == "MODEL_NOT_FOUND"
