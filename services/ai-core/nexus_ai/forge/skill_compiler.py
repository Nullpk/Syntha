import os
import re
import json
import uuid
import logging
import time
from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStatus
from nexus_ai.tools.registry import tool_registry

logger = logging.getLogger("nexus.forge.skills")

class SkillStatus(str, Enum):
    EXTRACTED = "EXTRACTED"
    VALIDATING = "VALIDATING"
    VERIFIED = "VERIFIED"
    ACTIVE = "ACTIVE"
    DEPRECATED = "DEPRECATED"
    DISABLED = "DISABLED"

class SkillParameter(BaseModel):
    name: str
    type: str = "string" # string, number, boolean, object
    description: str = ""
    default: Optional[Any] = None
    required: bool = True

class CompiledSkill(BaseModel):
    id: str
    name: str
    version: str = "1.0.0"
    domain: str = "general" # coding, automation, cad, browser
    description: str
    status: SkillStatus = SkillStatus.ACTIVE
    inputs: Dict[str, SkillParameter] = Field(default_factory=dict)
    required_tools: List[str] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)
    verification_rules: List[str] = Field(default_factory=list)
    execution_steps: List[Dict[str, Any]] = Field(default_factory=list)
    usage_count: int = 0
    success_count: int = 0
    created_at: float = Field(default_factory=lambda: 0.0)
    skill_type: str = 'workflow'
    instructions: str = ''
    package_sha256: Optional[str] = None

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
                        skill = CompiledSkill.model_validate(data) if hasattr(CompiledSkill, 'model_validate') else CompiledSkill.parse_obj(data)
                        self._skills[skill.id] = skill
                except Exception as e:
                    logger.warning(f"Failed to load skill {fname}: {e}")

    def save_skill(self, skill: CompiledSkill):
        if not re.fullmatch(r'[A-Za-z0-9_-]+', skill.id):
            raise ValueError('Invalid skill ID.')
        fpath = os.path.join(self.skills_dir, f"{skill.id}.json")
        temp_path = fpath + '.tmp'
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(skill.model_dump() if hasattr(skill, 'model_dump') else skill.dict(), f, indent=2)
        os.replace(temp_path, fpath)
        self._skills[skill.id] = skill

    def list_skills(self, reload: bool = False) -> List[CompiledSkill]:
        if reload or not self._skills:
            self._load_saved_skills()
        return list(self._skills.values())

    def get_skill(self, skill_id: str) -> Optional[CompiledSkill]:
        if skill_id not in self._skills:
            self._load_saved_skills()
        return self._skills.get(skill_id)

class SkillCompiler:
    """
    Layer A: Immediate Procedural Skill Acquisition.
    Extracts parameterized workflows from verified trajectories so Nullpk
    can instantly reuse them with varying user dimensions without neural retraining.
    """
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
        
        tools_used = set()
        permissions = set()
        discovered_params: Dict[str, SkillParameter] = {}
        exec_steps = []

        # Analyze steps to identify template parameters vs static parameters
        param_counter = 1
        for step in trajectory.steps:
            tool_name = step.tool_name
            if tool_name:
                tools_used.add(tool_name)
                tool_def = tool_registry.get_tool(tool_name)
                if tool_def:
                    for p in tool_def.required_permissions:
                        permissions.add(p)

            step_params = dict(step.parameters)
            parameterized_template = {}

            for k, v in step_params.items():
                # Parameterize dimensions, paths, and numeric values
                if isinstance(v, (int, float)) or (isinstance(v, str) and (k in ("path", "file_path", "filename", "w", "h", "d", "width", "height", "depth", "radius", "thickness"))):
                    param_var = f"{k}_{param_counter}"
                    ptype = "number" if isinstance(v, (int, float)) else "string"
                    discovered_params[param_var] = SkillParameter(
                        name=param_var,
                        type=ptype,
                        description=f"Parameterized {k} for step {step.action}",
                        default=v,
                        required=True
                    )
                    parameterized_template[k] = f"{{{{{param_var}}}}}"
                    param_counter += 1
                else:
                    parameterized_template[k] = v

            exec_steps.append({
                "action": step.action,
                "tool": tool_name,
                "template_parameters": parameterized_template
            })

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
            status=SkillStatus.ACTIVE,
            inputs=discovered_params,
            required_tools=sorted(list(tools_used)),
            permissions=sorted(list(permissions)),
            verification_rules=v_rules,
            execution_steps=exec_steps,
            created_at=trajectory.created_at
        )

        self.registry.save_skill(skill)
        logger.info(f"Successfully compiled parameterizable skill {skill.id} from trajectory {trajectory.id}")
        return skill

# Global singletons
skill_registry = SkillRegistry()
skill_compiler = SkillCompiler(skill_registry)
