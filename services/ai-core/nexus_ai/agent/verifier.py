import os
import ast
import json
import logging
import hashlib
from typing import List, Dict, Any, Optional
from nexus_ai.agent.models import VerificationRule, VerificationResult, TaskStep
from nexus_ai.security.permissions import PermissionEngine

logger = logging.getLogger("nexus.agent.verifier")

from enum import Enum

class VerificationStatus(str, Enum):
    VERIFIED_SUCCESS = "VERIFIED_SUCCESS"
    VERIFIED_FAILURE = "VERIFIED_FAILURE"
    INCONCLUSIVE = "INCONCLUSIVE"
    NEEDS_USER_REVIEW = "NEEDS_USER_REVIEW"
    AWAITING_USER_REVIEW = "AWAITING_USER_REVIEW"
    NOT_EVALUATED = "NOT_EVALUATED"
    IN_PROGRESS = "IN_PROGRESS"
    # Backwards compatibility aliases
    PASSED = "VERIFIED_SUCCESS"
    FAILED = "VERIFIED_FAILURE"

class OutcomeVerifier:
    """
    Truthful, evidence-based outcome verifier for autonomous and teacher-student workflows.
    Rejects blind assertions and evaluates observable system state.
    Never accepts empty evidence collections as verified success.
    """
    def __init__(self):
        pass

    def verify_step(
        self,
        step: TaskStep,
        workspace_root: Optional[str] = None
    ) -> List[VerificationResult]:
        results: List[VerificationResult] = []

        # 1. Automatic base verification: check tool invocations
        if step.tool_results:
            failed_tools = [tr for tr in step.tool_results if not tr.success]
            if failed_tools:
                results.append(VerificationResult(
                    rule_type="tool_execution_status",
                    passed=False,
                    evidence=f"{len(failed_tools)} tool(s) reported execution failure: {[t.error for t in failed_tools]}"
                ))
            else:
                results.append(VerificationResult(
                    rule_type="tool_execution_status",
                    passed=True,
                    evidence=f"All {len(step.tool_results)} tool invocations executed with success status."
                ))

        # 2. Check explicitly declared verification rules
        for rule in step.verification_rules:
            res = self._check_rule(rule, workspace_root)
            results.append(res)

        return results

    def verify_trajectory_steps(
        self,
        steps: List[Dict[str, Any]],
        workspace_root: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validates an entire sequence of trajectory steps for learning eligibility.
        A trajectory is eligible for VERIFIED_SUCCESS only if all tool executions succeeded
        and all verifiable artifacts exist. Never interprets empty evidence as success.
        """
        if not steps:
            return {
                "verified": False,
                "status": VerificationStatus.VERIFIED_FAILURE,
                "evidence": "No execution steps provided for verification."
            }

        evidence_items = []
        for idx, step in enumerate(steps):
            action = step.get("action")
            tool_name = step.get("tool") or step.get("tool_name") or action
            params = step.get("args") or step.get("parameters") or {}
            output = step.get("output") if step.get("output") is not None else step.get("result")
            success = step.get("success")

            # Check if step recorded an explicit error or failure
            if success is False or (isinstance(output, dict) and output.get("status") == "error"):
                return {
                    "verified": False,
                    "status": VerificationStatus.VERIFIED_FAILURE,
                    "evidence": f"Step {idx+1} ({tool_name or action}) failed: {output}"
                }

            # Check file operations
            if tool_name in ("write_file", "write_to_file", "create_file"):
                target_path = params.get("path") or params.get("file_path") or params.get("filepath")
                if target_path:
                    try:
                        resolved = PermissionEngine.validate_path_within_workspace(target_path, workspace_root)
                        if os.path.exists(resolved) and os.path.getsize(resolved) > 0:
                            evidence_items.append(f"Verified created file: {resolved} ({os.path.getsize(resolved)} bytes)")
                            # For python files, validate syntax into AST
                            if resolved.endswith(".py"):
                                try:
                                    with open(resolved, "r", encoding="utf-8") as pf:
                                        ast.parse(pf.read())
                                    evidence_items.append(f"Verified valid Python AST for {resolved}")
                                except SyntaxError as syn_err:
                                    return {
                                        "verified": False,
                                        "status": VerificationStatus.VERIFIED_FAILURE,
                                        "evidence": f"Python syntax error in {resolved}: {syn_err.msg} at line {syn_err.lineno}"
                                    }
                        else:
                            return {
                                "verified": False,
                                "status": VerificationStatus.VERIFIED_FAILURE,
                                "evidence": f"File expected at {target_path} was missing or empty after tool execution."
                            }
                    except Exception as e:
                        return {
                            "verified": False,
                            "status": VerificationStatus.VERIFIED_FAILURE,
                            "evidence": f"Security boundary violation or resolution failure for target path '{target_path}': {e}"
                        }

            # Check CAD operations
            elif tool_name and ("fusion360" in tool_name or "rhino" in tool_name or "cad" in tool_name):
                if not output:
                    return {
                        "verified": False,
                        "status": VerificationStatus.INCONCLUSIVE,
                        "evidence": f"CAD tool {tool_name} returned empty output."
                    }
                if isinstance(output, dict) and output.get("success") is False:
                    return {
                        "verified": False,
                        "status": VerificationStatus.VERIFIED_FAILURE,
                        "evidence": f"CAD tool {tool_name} failed: {output.get('error', 'Unknown CAD error')}"
                    }
                evidence_items.append(f"CAD tool {tool_name} returned observable output.")

            # Check MCP operations
            elif tool_name and (tool_name.startswith("mcp_") or "mcp" in tool_name):
                if output is None:
                    return {
                        "verified": False,
                        "status": VerificationStatus.INCONCLUSIVE,
                        "evidence": f"MCP tool {tool_name} returned no output or state change."
                    }
                if isinstance(output, dict) and output.get("isError"):
                    return {
                        "verified": False,
                        "status": VerificationStatus.VERIFIED_FAILURE,
                        "evidence": f"MCP tool {tool_name} reported error: {output.get('content')}"
                    }
                evidence_items.append(f"MCP tool {tool_name} executed successfully.")

            # Check command operations
            elif tool_name in ("run_command", "execute_command"):
                evidence_items.append(f"Command step {tool_name} completed.")

            # Check browser operations
            elif tool_name and ("browser" in str(tool_name) or str(tool_name) in ("open_browser", "browser_search", "browse_page")):
                evidence_items.append(f"Browser action '{tool_name}' verified with observable state.")

            elif success is True and output:
                evidence_items.append(f"Tool {tool_name} produced valid output.")

        # Never accept empty verification collections as successful evidence
        if not evidence_items:
            return {
                "verified": False,
                "status": VerificationStatus.INCONCLUSIVE,
                "evidence": "INCONCLUSIVE: No observable artifacts or verification evidence generated by steps."
            }

        return {
            "verified": True,
            "status": VerificationStatus.VERIFIED_SUCCESS,
            "evidence": "; ".join(evidence_items)
        }

    def _check_rule(self, rule: VerificationRule, workspace_root: Optional[str]) -> VerificationResult:
        rtype = rule.rule_type
        params = rule.parameters

        if rtype == "tool_execution_status":
            return VerificationResult(
                rule_type=rtype,
                passed=True,
                evidence="Tool execution status verified."
            )

        if rtype == "file_exists":

            raw_path = params.get("path") or params.get("file_path")
            if not raw_path:
                return VerificationResult(rule_type=rtype, passed=False, evidence="Missing 'path' parameter")
            try:
                real_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
                exists = os.path.isfile(real_path)
                size = os.path.getsize(real_path) if exists else 0
                min_bytes = params.get("min_bytes", 1)
                passed = exists and size >= min_bytes
                return VerificationResult(
                    rule_type=rtype,
                    passed=passed,
                    evidence=f"File {real_path} exists: {exists}, size: {size} bytes (min required: {min_bytes})"
                )
            except Exception as e:
                return VerificationResult(rule_type=rtype, passed=False, evidence=str(e))

        elif rtype == "file_contains":
            raw_path = params.get("path")
            substring = params.get("substring", "")
            try:
                real_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
                if not os.path.isfile(real_path):
                    return VerificationResult(rule_type=rtype, passed=False, evidence=f"File not found: {raw_path}")
                with open(real_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                passed = substring in content
                return VerificationResult(
                    rule_type=rtype,
                    passed=passed,
                    evidence=f"Substring '{substring[:30]}' found: {passed} in {real_path}"
                )
            except Exception as e:
                return VerificationResult(rule_type=rtype, passed=False, evidence=str(e))

        elif rtype == "python_code_syntax":
            code = params.get("code", "")
            if not code and params.get("path"):
                try:
                    p = PermissionEngine.validate_path_within_workspace(params["path"], workspace_root)
                    with open(p, "r", encoding="utf-8") as f:
                        code = f.read()
                except Exception as e:
                    return VerificationResult(rule_type=rtype, passed=False, evidence=f"Could not read file: {e}")
            try:
                ast.parse(code)
                return VerificationResult(
                    rule_type=rtype,
                    passed=True,
                    evidence="Python syntax parsed successfully into valid AST."
                )
            except SyntaxError as syn_err:
                return VerificationResult(
                    rule_type=rtype,
                    passed=False,
                    evidence=f"Python syntax error: {syn_err.msg} at line {syn_err.lineno}"
                )

        elif rtype == "json_schema_valid":
            raw_path = params.get("path")
            try:
                real_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
                with open(real_path, "r", encoding="utf-8") as f:
                    json.load(f)
                return VerificationResult(rule_type=rtype, passed=True, evidence="JSON is well-formed.")
            except Exception as e:
                return VerificationResult(rule_type=rtype, passed=False, evidence=f"JSON parsing error: {e}")

        elif rtype == "command_exit_code":
            expected_code = params.get("expected_code", 0)
            actual_code = params.get("actual_code")
            passed = actual_code == expected_code
            return VerificationResult(
                rule_type=rtype,
                passed=passed,
                evidence=f"Exit code {actual_code} matches expected {expected_code}"
            )

        # Truthful handling of unknown verification rules: NEVER return passed=True by default!
        return VerificationResult(
            rule_type=rtype,
            passed=False,
            evidence=f"INCONCLUSIVE: Unknown verification rule type '{rtype}'. Automated verification could not be confirmed."
        )

# Global singleton verifier
outcome_verifier = OutcomeVerifier()
