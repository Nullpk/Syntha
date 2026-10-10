from typing import Dict, Any, List

class VLMContextEngine:
    """
    Receives base64-encoded screenshots from the Rust background worker
    and maintains a rolling window of recent visual context.
    
    When an LLM query requires visual understanding, this engine can attach
    the most relevant recent frames to the prompt for a Vision-Language Model
    (e.g., GPT-4o, Claude 3.5 Sonnet, or LLaVA).
    """
    
    def __init__(self, max_frames: int = 10):
        self.max_frames = max_frames
        self.rolling_buffer: List[str] = []
        
    def add_frame(self, base64_image: str):
        """Called by the FastAPI endpoint when Rust sends a new frame."""
        self.rolling_buffer.append(base64_image)
        if len(self.rolling_buffer) > self.max_frames:
            self.rolling_buffer.pop(0)
            
    def get_latest_frame(self) -> str:
        if not self.rolling_buffer:
            return ""
        return self.rolling_buffer[-1]
        
    async def analyze_current_screen(self, query: str) -> str:
        """
        Takes the latest screenshot and passes it to the VLM 
        to answer a specific user query about what is on screen.
        """
        frame = self.get_latest_frame()
        if not frame:
            return "No recent visual context available."
            
        print(f"[VLM] Analyzing frame for query: {query}")
        
        # Simulate a VLM analyzing the base64 image
        # In production, this would hit litellm / OpenAI Vision endpoint
        return "Based on the screen, you are looking at a code editor in a Tauri project."

# Singleton instance
vlm_engine = VLMContextEngine()
