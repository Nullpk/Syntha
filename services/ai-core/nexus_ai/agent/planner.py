import json
from typing import List, Dict, Any
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage

class TaskPlanner:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    async def create_plan(self, objective: str) -> List[Dict[str, str]]:
        system_prompt = """You are an expert AI Planner. Break down the user's objective into a logical sequence of actionable steps.
Output strictly as a JSON array of objects, where each object has a 'step_name' and 'description'.
Example:
[
  {"step_name": "Read File", "description": "Read the contents of the target file."},
  {"step_name": "Analyze", "description": "Identify errors in the read file."}
]"""
        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=objective)
        ]
        
        request = ChatRequest(
            model="default",
            messages=messages,
            temperature=0.2,
            stream=False
        )
        
        response = await self.provider.chat(request)
        try:
            # Strip markdown code blocks if present
            content = response.content.strip()
            if content.startswith("```json"):
                content = content[7:-3].strip()
            elif content.startswith("```"):
                content = content[3:-3].strip()
                
            plan = json.loads(content)
            return plan
        except Exception as e:
            print(f"Failed to parse plan: {e}")
            return [{"step_name": "Execute Request", "description": objective}]
