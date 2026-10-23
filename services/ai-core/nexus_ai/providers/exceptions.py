"""
Typed error contracts for Nexus LLM providers and inference gateways.
Ensures model infrastructure failures, timeouts, context limits, and memory errors
are represented as explicit typed exceptions rather than fabricated assistant content.
"""

from enum import Enum
from typing import Optional, Dict, Any

class ModelErrorCode(str, Enum):
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    MODEL_LOAD_FAILED = "MODEL_LOAD_FAILED"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    INFERENCE_FAILED = "INFERENCE_FAILED"
    INFERENCE_TIMEOUT = "INFERENCE_TIMEOUT"
    CONTEXT_LIMIT_EXCEEDED = "CONTEXT_LIMIT_EXCEEDED"
    INVALID_GENERATION = "INVALID_GENERATION"
    UNSUPPORTED_CAPABILITY = "UNSUPPORTED_CAPABILITY"
    GPU_OUT_OF_MEMORY = "GPU_OUT_OF_MEMORY"
    REQUEST_CANCELLED = "REQUEST_CANCELLED"


class ModelInferenceError(RuntimeError):
    """Base class for all model inference errors in Nexus."""
    def __init__(
        self,
        message: str,
        code: ModelErrorCode = ModelErrorCode.INFERENCE_FAILED,
        model: Optional[str] = None,
        provider: Optional[str] = "nullpk",
        http_status: int = 500,
        retryable: bool = False,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.model = model
        self.provider = provider
        self.http_status = http_status
        self.retryable = retryable
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": {
                "message": self.message,
                "type": self.code.value,
                "code": self.code.value,
                "model": self.model,
                "provider": self.provider,
                "retryable": self.retryable,
                "details": self.details
            }
        }


class ModelNotFoundError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.MODEL_NOT_FOUND,
            model=model,
            http_status=404,
            retryable=False,
            **kwargs
        )


class ModelLoadFailedError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.MODEL_LOAD_FAILED,
            model=model,
            http_status=503,
            retryable=True,
            **kwargs
        )


class ModelUnavailableError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.MODEL_UNAVAILABLE,
            model=model,
            http_status=503,
            retryable=True,
            **kwargs
        )


class InferenceFailedError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.INFERENCE_FAILED,
            model=model,
            http_status=500,
            retryable=False,
            **kwargs
        )


class InferenceTimeoutError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.INFERENCE_TIMEOUT,
            model=model,
            http_status=504,
            retryable=True,
            **kwargs
        )


class ContextLimitExceededError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.CONTEXT_LIMIT_EXCEEDED,
            model=model,
            http_status=400,
            retryable=False,
            **kwargs
        )


class InvalidGenerationError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.INVALID_GENERATION,
            model=model,
            http_status=422,
            retryable=True,
            **kwargs
        )


class UnsupportedCapabilityError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.UNSUPPORTED_CAPABILITY,
            model=model,
            http_status=400,
            retryable=False,
            **kwargs
        )


class GpuOutOfMemoryError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.GPU_OUT_OF_MEMORY,
            model=model,
            http_status=503,
            retryable=True,
            **kwargs
        )


class RequestCancelledError(ModelInferenceError):
    def __init__(self, message: str, model: Optional[str] = None, **kwargs):
        super().__init__(
            message=message,
            code=ModelErrorCode.REQUEST_CANCELLED,
            model=model,
            http_status=499,
            retryable=False,
            **kwargs
        )
