from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

class TeacherInfo(BaseModel):
    provider_id: str
    display_name: str
    model_identifier: str
    context_window: int
    cost_per_m_input_usd: float
    cost_per_m_output_usd: float
    supports_structured_tools: bool = True
    active: bool = True

class TeacherRegistry:
    """
    Manages frontier model teacher configurations and verified pricing metrics.
    """
    def __init__(self):
        self._teachers: Dict[str, TeacherInfo] = {}
        self._seed_teachers()

    def _seed_teachers(self):
        self._teachers["claude"] = TeacherInfo(
            provider_id="claude",
            display_name="Anthropic Claude 3.5 Sonnet",
            model_identifier="claude-3-5-sonnet-20241022",
            context_window=200000,
            cost_per_m_input_usd=3.0,
            cost_per_m_output_usd=15.0,
            supports_structured_tools=True
        )
        self._teachers["openai"] = TeacherInfo(
            provider_id="openai",
            display_name="OpenAI GPT-4o",
            model_identifier="gpt-4o",
            context_window=128000,
            cost_per_m_input_usd=2.5,
            cost_per_m_output_usd=10.0,
            supports_structured_tools=True
        )
        self._teachers["gemini"] = TeacherInfo(
            provider_id="gemini",
            display_name="Google Gemini 1.5 Pro",
            model_identifier="gemini-1.5-pro",
            context_window=1000000,
            cost_per_m_input_usd=1.25,
            cost_per_m_output_usd=5.0,
            supports_structured_tools=True
        )

    def get_teacher(self, provider_id: str) -> Optional[TeacherInfo]:
        return self._teachers.get(provider_id)

    def list_teachers(self) -> List[TeacherInfo]:
        return list(self._teachers.values())

teacher_registry = TeacherRegistry()
