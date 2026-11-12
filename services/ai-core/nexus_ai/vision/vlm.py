import hashlib
import time
from typing import Dict, Any, List, Optional

class ScreenFrame:
    def __init__(self, base64_data: str, timestamp: float, frame_hash: str):
        self.base64_data = base64_data
        self.timestamp = timestamp
        self.frame_hash = frame_hash

class VLMContextEngine:
    """
    Receives base64-encoded screenshots from the Rust background worker
    and maintains a rolling window of recent visual context.
    
    When an LLM query requires visual understanding, this engine attaches
    the most recent frames to a vision-capable provider (e.g., GPT-4o, Claude 3.5 Sonnet,
    Gemini 1.5, or local multimodal model).
    """
    
    def __init__(self, max_frames: int = 10):
        self.max_frames = max_frames
        self.rolling_buffer: List[ScreenFrame] = []
        self._last_change_time: float = 0.0
        
    def add_frame(self, base64_image: str) -> bool:
        """
        Called when Rust sends a new frame. Computes hash and tracks screen changes.
        Returns True if screen changed, False if identical to previous frame.
        """
        if not base64_image:
            return False
            
        frame_hash = hashlib.sha256(base64_image[:2048].encode('utf-8')).hexdigest()
        now = time.time()
        
        has_changed = True
        if self.rolling_buffer and self.rolling_buffer[-1].frame_hash == frame_hash:
            has_changed = False
        else:
            self._last_change_time = now
            
        frame = ScreenFrame(base64_data=base64_image, timestamp=now, frame_hash=frame_hash)
        self.rolling_buffer.append(frame)
        if len(self.rolling_buffer) > self.max_frames:
            self.rolling_buffer.pop(0)
            
        return has_changed
            
    def get_latest_frame(self) -> Optional[str]:
        if not self.rolling_buffer:
            return None
        return self.rolling_buffer[-1].base64_data
        
    def get_status(self) -> Dict[str, Any]:
        return {
            "buffered_frames": len(self.rolling_buffer),
            "has_frame": len(self.rolling_buffer) > 0,
            "last_timestamp": self.rolling_buffer[-1].timestamp if self.rolling_buffer else 0.0,
            "last_change_time": self._last_change_time
        }
        
    async def analyze_current_screen(self, query: str, provider: Any = None, model: Optional[str] = None) -> str:
        """
        Takes the latest screenshot and passes it to the VLM 
        to answer a specific user query about what is on screen.
        """
        frame = self.get_latest_frame()
        if not frame:
            return "No recent visual context available. Ensure Screen Vision is enabled in settings."
            
        if not provider:
            return (
                "Vision Analysis Unavailable: No vision-capable model provider is active. "
                "Please configure an OpenAI (GPT-4o), Anthropic (Claude 3.5), Gemini, or local multimodal model."
            )
            
        # If a provider is supplied, invoke real multimodal inference
        try:
            # Check if provider has multimodal chat method
            if hasattr(provider, "chat_multimodal"):
                return await provider.chat_multimodal(prompt=query, image_base64=frame, model=model)
            elif hasattr(provider, "chat"):
                from nexus_ai.providers.base import ChatMessage, ChatRequest
                system_prompt = "You are an AI visual perception assistant. Analyze the user's screen capture accurately."
                user_msg = f"{query}\n[Attached screen frame: base64 image ({len(frame)} bytes)]"
                req = ChatRequest(
                    model=model or "default",
                    messages=[
                        ChatMessage(role="system", content=system_prompt),
                        ChatMessage(role="user", content=user_msg),
                    ],
                    metadata={"image_base64": frame},
                )
                resp = await provider.chat(req)
                return resp.content if hasattr(resp, "content") else str(resp)
            else:
                return f"Configured provider ({type(provider).__name__}) does not support multimodal vision analysis."
        except Exception as e:
            return f"Vision Model Error: Failed to execute multimodal analysis: {str(e)}"

# Singleton instance
vlm_engine = VLMContextEngine()
