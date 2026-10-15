import uuid
import logging
from typing import Dict, Any, List, Optional
from nexus_ai.research.data.provenance import TrainingExample
from .solution_verifier import solution_verifier
from nexus_ai.forge.trajectories import trajectory_recorder

logger = logging.getLogger("nexus.research.distillation.distiller")

class KnowledgeDistiller:
    """
    Distills verified teacher demonstrations into curated training examples and skills.
    """
    def __init__(self, verifier=None, recorder=None):
        self.verifier = verifier or solution_verifier
        self.recorder = recorder or trajectory_recorder

    def distill_tool_demonstration(
        self,
        instruction: str,
        teacher_model: str,
        tool_sequence: List[Dict[str, Any]],
        execution_evidence: str,
        session_id: Optional[str] = None,
        consent_status: bool = True
    ) -> Optional[TrainingExample]:
        # 1. Verify tool calls
        valid, reason = self.verifier.verify_tool_sequence(tool_sequence)
        if not valid:
            logger.warning(f"Distillation rejected demonstration: {reason}")
            return None

        # 2. Record to Forge Trajectory
        traj = self.recorder.record_trajectory(
            objective=instruction,
            model_identity=teacher_model,
            steps=[
                {
                    "action": "tool_call",
                    "tool_name": step.get("tool_name"),
                    "parameters": step.get("parameters", {}),
                    "evidence": execution_evidence
                }
                for step in tool_sequence
            ],
            verification_passed=True,
            consent_eligible=consent_status
        )

        # 3. Create TrainingExample
        ex = TrainingExample(
            example_id=str(uuid.uuid4()),
            source_type="direct_teacher",
            source_model=teacher_model,
            source_session=session_id,
            task_category="tool_use",
            instruction=instruction,
            tool_sequence=tool_sequence,
            execution_outcome="SUCCESS",
            verification_evidence=execution_evidence,
            consent_status=consent_status,
            training_eligibility=True,
            quality_score=1.0
        )
        ex.content_hash = ex.compute_hash()
        return ex

    def distill_code_demonstration(
        self,
        instruction: str,
        teacher_model: str,
        code_solution: str,
        test_evidence: str,
        session_id: Optional[str] = None,
        consent_status: bool = True
    ) -> Optional[TrainingExample]:
        valid, reason = self.verifier.verify_code_solution(code_solution)
        if not valid:
            logger.warning(f"Distillation rejected code: {reason}")
            return None

        ex = TrainingExample(
            example_id=str(uuid.uuid4()),
            source_type="direct_teacher",
            source_model=teacher_model,
            source_session=session_id,
            task_category="coding",
            instruction=instruction,
            tool_sequence=[],
            execution_outcome="SUCCESS",
            verification_evidence=f"```python\n{code_solution}\n```\nTest Evidence: {test_evidence}",
            consent_status=consent_status,
            training_eligibility=True,
            quality_score=1.0
        )
        ex.content_hash = ex.compute_hash()
        return ex

knowledge_distiller = KnowledgeDistiller()
