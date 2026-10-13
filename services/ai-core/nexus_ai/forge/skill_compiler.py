import os
import json
import uuid
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStatus
from nexus_ai.tools.registry import tool_registry

logger = logging.getLogger("nexus.forge.skills")

class CompiledSkill(BaseModel):
    id: str
    name: str
    version: str = "1.0.0"
    domain: str = "general" # coding, automation, cad, browser
    description: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    required_tools: List[str] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)
    verification_rules: List[str] = Field(default_factory=list)
    execution_steps: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: float = Field(default_factory=lambda: 0.0)

class SkillRegistry:
    def __init__(self, skills_dir: Optional[str] = None):
        if not skills_dir:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.skills_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "skills"))
        else:
            self.skills_dir = skills_dir
        os.makedirs(self.skills_dir, exist_ok=True)
        self._skills: Dict[str, CompiledSkill] = {}
        self._load_saved_skills()

    def _load_saved_skills(self):
        for fname in os.listdir(self.skills_dir):
            if fname.endswith(".json"):
                fpath = os.path.join(self.skills_dir, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        skill = CompiledSkill.parse_obj(data)
                        self._skills[skill.id] = skill
                except Exception as e:
                    logger.warning(f"Failed to load skill {fname}: {e}")

    def save_skill(self, skill: CompiledSkill):
        self._skills[skill.id] = skill
        fpath = os.path.join(self.skills_dir, f"{skill.id}.json")
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(skill.dict(), f, indent=2)

    def list_skills(self) -> List[CompiledSkill]:
        return list(self._skills.values())

    def get_skill(self, skill_id: str) -> Optional[CompiledSkill]:
        return self._skills.get(skill_id)

class SkillCompiler:
    def __init__(self, registry: Optional[SkillRegistry] = None):
        self.registry = registry or SkillRegistry()

    def compile_trajectory_to_skill(
        self,
        trajectory: Trajectory,
        skill_id: Optional[str] = None,
        domain: str = "general"
    ) -> CompiledSkill:
        if not trajectory.verification_passed:
            raise ValueError("Only verified trajectories can be compiled into skills.")

        s_id = skill_id or f"skill_{uuid.uuid4().hex[:8]}"
        
        # 1. Identify required tools and permissions
        tools_used = set()
        permissions = set()
        exec_steps = []

        for step in trajectory.steps:
            if step.tool_name:
                tools_used.add(step.tool_name)
                tool_def = tool_registry.get_tool(step.tool_name)
                if tool_def:
                    for p in tool_def.required_permissions:
                        permissions.add(p)

            exec_steps.append({
                "action": step.action,
                "tool": step.tool_name,
                "template_parameters": step.parameters
            })

        # 2. Extract verification rules from evidence
        v_rules = ["tool_execution_status"]
        for s in trajectory.steps:
            if s.verification_evidence:
                v_rules.append(f"check_{s.action}")

        skill = CompiledSkill(
            id=s_id,
            name=f"Workflow: {trajectory.objective[:40]}",
            version="1.0.0",
            domain=domain,
            description=f"Parameterized procedural workflow learned from verified trajectory {trajectory.id}",
            inputs={"context": {"type": "object", "description": "Workflow execution context"}},
            required_tools=sorted(list(tools_used)),
            permissions=sorted(list(permissions)),
            verification_rules=v_rules,
            execution_steps=exec_steps,
            created_at=trajectory.created_at
        )

        self.registry.save_skill(skill)
        logger.info(f"Successfully compiled skill {skill.id} from trajectory {trajectory.id}")
        return skill

# Global singletons
skill_registry = SkillRegistry()
skill_compiler = SkillCompiler(skill_registry)
