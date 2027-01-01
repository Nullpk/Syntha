"""
Nexus Forge Stdio MCP Server

Allows external agents (Antigravity, Claude Desktop, Cursor, etc.) to record
verified task trajectories and compile reusable skills directly into Nullpk's
learning pipeline (The Forge).

Run with:
    python -m nexus_ai.mcp.server
"""

import json
import os
import sys
from typing import Any, Dict, List, Optional

# Ensure services/ai-core is on sys.path when launched directly
_AI_CORE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _AI_CORE_DIR not in sys.path:
    sys.path.insert(0, _AI_CORE_DIR)

from nexus_ai.forge.auto_trainer import auto_learning_controller  # noqa: E402
from nexus_ai.forge.skill_compiler import skill_compiler, skill_registry  # noqa: E402
from nexus_ai.forge.trajectories import trajectory_recorder  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "nexus-forge-mcp", "version": "0.1.0"}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "nexus_record_trajectory",
        "description": (
            "Record a completed task trajectory from an external AI (Claude, ChatGPT, Antigravity) "
            "into Nexus Forge so Nullpk can learn from it. Optionally compiles it into a reusable Skill."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "objective": {
                    "type": "string",
                    "description": "What the user asked to build or accomplish.",
                },
                "model_identity": {
                    "type": "string",
                    "description": "Teacher model identity, e.g. 'claude-sonnet-4', 'gpt-4o', 'antigravity'.",
                },
                "steps": {
                    "type": "array",
                    "description": "Ordered list of tool/script steps executed to complete the objective.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "action": {"type": "string"},
                            "tool_name": {"type": "string"},
                            "parameters": {"type": "object"},
                            "output": {},
                            "success": {"type": "boolean"},
                            "verification_evidence": {"type": "string"},
                        },
                        "required": ["action"],
                    },
                },
                "verification_passed": {
                    "type": "boolean",
                    "description": "True if the outcome was verified working in the target software.",
                    "default": True,
                },
                "consent_eligible": {"type": "boolean", "default": True},
                "training_approved": {"type": "boolean", "default": True},
                "outcome_evidence": {"type": "string"},
                "compile_skill": {
                    "type": "boolean",
                    "description": "If true and verification_passed is true, immediately compile a reusable Skill.",
                    "default": False,
                },
                "skill_domain": {"type": "string", "default": "general"},
            },
            "required": ["objective", "steps"],
        },
    },
    {
        "name": "nexus_compile_skill",
        "description": "Compile a recorded trajectory in Nexus Forge into a reusable parameterized Skill for Nullpk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trajectory_id": {"type": "string"},
                "skill_id": {"type": "string"},
                "domain": {"type": "string", "default": "general"},
            },
            "required": ["trajectory_id"],
        },
    },
    {
        "name": "nexus_list_skills",
        "description": "List all reusable Skills currently available to Nullpk in Nexus Forge.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "nexus_list_trajectories",
        "description": "List recent recorded trajectories in Nexus Forge.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "nexus_get_training_curriculum",
        "description": "Analyze Nullpk's failed/unverified trajectories and return priority learning gaps plus auto-training readiness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 8},
            },
        },
    },
]


def _call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "nexus_record_trajectory":
        objective = arguments.get("objective")
        steps = arguments.get("steps")
        if not objective or not isinstance(steps, list):
            raise ValueError("Missing required 'objective' (str) or 'steps' (list).")
        verification_passed = bool(arguments.get("verification_passed", True))
        traj = trajectory_recorder.record_trajectory(
            objective=objective,
            model_identity=arguments.get("model_identity") or "external-teacher",
            steps=steps,
            provenance=arguments.get("provenance") or "cloud_teacher",
            verification_passed=verification_passed,
            consent_eligible=bool(arguments.get("consent_eligible", True)),
            training_approved=bool(arguments.get("training_approved", True)),
            outcome_evidence=arguments.get("outcome_evidence"),
        )
        result: Dict[str, Any] = {
            "status": "recorded",
            "trajectory_id": traj.id,
            "trajectory_status": traj.status.value,
        }
        if arguments.get("compile_skill") and verification_passed:
            skill = skill_compiler.compile_trajectory_to_skill(
                traj,
                domain=arguments.get("skill_domain") or "general",
            )
            result["compiled_skill_id"] = skill.id
            result["compiled_skill_name"] = skill.name
        return result

    if name == "nexus_compile_skill":
        traj_id = arguments.get("trajectory_id")
        if not traj_id:
            raise ValueError("Missing 'trajectory_id'.")
        traj = trajectory_recorder.get_trajectory(traj_id)
        if not traj:
            raise ValueError(f"Trajectory '{traj_id}' not found.")
        skill = skill_compiler.compile_trajectory_to_skill(
            traj,
            skill_id=arguments.get("skill_id"),
            domain=arguments.get("domain") or "general",
        )
        return {"status": "compiled", "skill_id": skill.id, "name": skill.name, "steps": len(skill.execution_steps)}

    if name == "nexus_list_skills":
        skills = skill_registry.list_skills(reload=True)
        return {
            "skills": [
                {
                    "id": s.id,
                    "name": s.name,
                    "domain": s.domain,
                    "description": s.description,
                    "status": s.status.value if hasattr(s.status, "value") else str(s.status),
                    "step_count": len(s.execution_steps),
                }
                for s in skills
            ]
        }

    if name == "nexus_list_trajectories":
        limit = int(arguments.get("limit", 20))
        trajs = trajectory_recorder.list_trajectories(limit=limit)
        return {
            "trajectories": [
                {
                    "id": t.id,
                    "objective": t.objective,
                    "model_identity": t.model_identity,
                    "provenance": t.provenance,
                    "status": t.status.value,
                    "verification_passed": t.verification_passed,
                    "step_count": len(t.steps),
                }
                for t in trajs
            ]
        }

    if name == "nexus_get_training_curriculum":
        limit = int(arguments.get("limit", 8))
        return {
            "curriculum": auto_learning_controller.propose_curriculum(limit=limit),
            "auto_train_readiness": auto_learning_controller.evaluate_readiness(),
        }

    raise ValueError(f"Unknown tool: {name}")


def handle_jsonrpc_message(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Process a single JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
    msg_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    # Notifications have no id and expect no response
    if msg_id is None:
        return None

    try:
        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            payload = _call_tool(tool_name, tool_args)
            result = {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2, default=str)}],
                "isError": False,
            }
        else:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    except Exception as exc:
        if method == "tools/call":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def main():
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err_resp) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_jsonrpc_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
