import pytest
import os
from nexus_ai.providers.nullpk_provider import NullpkProvider
from nexus_ai.providers.base import ChatRequest, ChatMessage
from nexus_ai.providers.exceptions import (
    ModelInferenceError,
    ModelNotFoundError,
    ModelLoadFailedError,
    GpuOutOfMemoryError,
    ContextLimitExceededError,
    InferenceFailedError,
    ModelErrorCode,
)

@pytest.mark.asyncio
async def test_nullpk_missing_model_raises_typed_error(tmp_path):
    """
    Assert that requesting a non-existent model raises ModelNotFoundError
    and NEVER returns a fake assistant response with 'nullpk-local-notice'.
    """
    empty_dir = str(tmp_path / "models")
    os.makedirs(empty_dir, exist_ok=True)
    provider = NullpkProvider(models_dir=empty_dir, preferred_model="non-existent-model")
    
    req = ChatRequest(
        model="non-existent-model",
        messages=[ChatMessage(role="user", content="Hello")]
    )
    
    with pytest.raises(ModelNotFoundError) as exc_info:
        await provider.chat(req)
        
    err = exc_info.value
    assert err.code == ModelErrorCode.MODEL_NOT_FOUND
    assert err.http_status == 404
    assert "not found" in str(err).lower()


@pytest.mark.asyncio
async def test_nullpk_corrupted_model_raises_load_failed(tmp_path):
    """
    Assert that a corrupted GGUF file raises ModelLoadFailedError
    and never fabricates assistant content.
    """
    corrupt_dir = str(tmp_path / "corrupt_models")
    os.makedirs(corrupt_dir, exist_ok=True)
    corrupt_file = os.path.join(corrupt_dir, "corrupt-model.gguf")
    with open(corrupt_file, "wb") as f:
        f.write(b"NOT_A_VALID_GGUF_HEADER_DATA_1234567890")
        
    provider = NullpkProvider(models_dir=corrupt_dir, preferred_model="corrupt-model")
    req = ChatRequest(
        model="corrupt-model",
        messages=[ChatMessage(role="user", content="Hello")]
    )
    
    with pytest.raises(ModelLoadFailedError) as exc_info:
        await provider.chat(req)
        
    err = exc_info.value
    assert err.code == ModelErrorCode.MODEL_LOAD_FAILED
    assert err.http_status == 503


@pytest.mark.asyncio
async def test_nullpk_streaming_missing_model_raises_typed_error(tmp_path):
    """
    Assert that stream_chat on a missing model raises ModelNotFoundError
    rather than emitting fake notice text.
    """
    empty_dir = str(tmp_path / "models")
    os.makedirs(empty_dir, exist_ok=True)
    provider = NullpkProvider(models_dir=empty_dir, preferred_model="ghost-model")
    
    req = ChatRequest(
        model="ghost-model",
        messages=[ChatMessage(role="user", content="Hello")]
    )
    
    with pytest.raises(ModelNotFoundError):
        async for chunk in provider.stream_chat(req):
            pass
