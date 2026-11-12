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

    def reconcile_trajectory(self, steps, workspace_root=None):
        """Retain history, but identify failures with concrete later recovery evidence."""
        rows = [dict(row) for row in steps]

        def path(row):
            params = row.get('parameters') or row.get('args') or {}
            raw = params.get('path') or params.get('file_path') or params.get('filepath')
            if not raw:
                return None
            try:
                return os.path.normcase(PermissionEngine.validate_path_within_workspace(raw, workspace_root))
            except (ValueError, PermissionError):
                return None

        for index, row in enumerate(rows):
            row['_recovered'] = False  # Never trust caller-supplied recovery claims.
            if row.get('success') is not False:
                continue
            for later in rows[index + 1:]:
                if later.get('success') is not True:
                    continue
                same_call = (row.get('parameters') is not None and later.get('parameters') is not None and
                             row.get('tool') == later.get('tool') and
                             (row.get('parameters') or {}) == (later.get('parameters') or {}))
                missing_read = (row.get('error_code') == 'NOT_FOUND' and row.get('tool') == 'read_file' and
                                later.get('tool') in ('read_file', 'write_file', 'create_file'))
                if missing_read:
                    target = path(row)
                    missing_read = bool(target and target == path(later) and os.path.isfile(target))
                if same_call or missing_read:
                    row['_recovered'] = True
                    row['_recovery_evidence'] = f"Recovered by later successful {later.get('tool')} operation"
                    break
        return rows

    def verify_step(
        self,
        step: TaskStep,
        workspace_root: Optional[str] = None
    ) -> List[VerificationResult]:
        results: List[VerificationResult] = []

        # Empty checks are not evidence. A model's completion claim cannot stand
        # in for execution or an independently checked artifact.
        if not step.tool_results and not any(rule.rule_type != 'tool_execution_status' for rule in step.verification_rules):
            return [VerificationResult(rule_type='execution_evidence', passed=False,
                evidence='No tool execution evidence for this step. Call an available tool with its required JSON arguments and observe the result before claiming completion.')]

        # 1. Automatic base verification: check tool invocations
        if step.tool_results:
            invocations = {inv.id: inv for inv in step.tool_invocations}
            rows = [{'tool': tr.tool_name, 'parameters': invocations[tr.invocation_id].arguments if tr.invocation_id in invocations else None,
                     'success': tr.success, 'error_code': tr.error_code, 'output': tr.output, 'error': tr.error}
                    for tr in step.tool_results]
            reconciled = self.reconcile_trajectory(rows, workspace_root)
            failed_tools = [row for row in reconciled if not row['success'] and not row['_recovered']]
            if failed_tools:
                results.append(VerificationResult(
                    rule_type="tool_execution_status",
                    passed=False,
                    evidence=f"{len(failed_tools)} unresolved tool failure(s): {[t['error'] for t in failed_tools]}"
                ))
            else:
                results.append(VerificationResult(
                    rule_type="tool_execution_status",
                    passed=True,
                    evidence=f"No unresolved tool failures; {sum(r['_recovered'] for r in reconciled)} recovered attempt(s) retained in history."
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
        for idx, step in enumerate(self.reconcile_trajectory(steps, workspace_root)):
            if step['_recovered']:
                evidence_items.append(step['_recovery_evidence'])
                continue
            action = step.get("action")
            tool_name = step.get("tool") or step.get("tool_name") or action
            if tool_name == 'discover_tools':
                # Loading a schema is preparation, not evidence that requested
                # external work or an artifact has been completed.
                continue
            params = step.get("args") or step.get("parameters") or {}
            output = step.get("output") if step.get("output") is not None else step.get("result")
            success = step.get("success")

            # Check if step recorded an explicit error or failure
            if success is False or (isinstance(output, dict) and (output.get('error') or output.get('success') is False or output.get('status') in ('error', 'failed', 'blocked', 'unavailable'))):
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

            # Check OpenCode execution operations
            elif tool_name == "opencode_execute":
                diffs = output.get("diffs", []) if isinstance(output, dict) else []
                reply_text = output.get("reply", "") if isinstance(output, dict) else str(output)
                if diffs:
                    for d in diffs:
                        fpath = d.get("file") or d.get("path")
                        if fpath:
                            try:
                                resolved = PermissionEngine.validate_path_within_workspace(fpath, workspace_root)
                                if os.path.exists(resolved):
                                    evidence_items.append(f"OpenCode modified file: {resolved} ({os.path.getsize(resolved)} bytes)")
                                    if resolved.endswith(".py"):
                                        with open(resolved, "r", encoding="utf-8", errors="replace") as pf:
                                            ast.parse(pf.read())
                                        evidence_items.append(f"Verified valid Python AST for {resolved}")
                            except Exception as ast_err:
                                return {
                                    "verified": False,
                                    "status": VerificationStatus.VERIFIED_FAILURE,
                                    "evidence": f"OpenCode modified invalid file {fpath}: {ast_err}"
                                }
                else:
                    evidence_items.append(f"OpenCode executed turn: {reply_text[:120]}")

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

        if rtype == 'file_content_equals':
            try:
                target = PermissionEngine.validate_path_within_workspace(params['path'], workspace_root)
                with open(target, 'r', encoding='utf-8') as source:
                    actual = source.read()
                expected = params['content']
                passed = isinstance(expected, str) and actual == expected
                return VerificationResult(rule_type=rtype, passed=passed,
                                          evidence='File content matches declared result.' if passed else 'File content differs from declared result.')
            except (OSError, ValueError, KeyError, PermissionError) as exc:
                return VerificationResult(rule_type=rtype, passed=False, evidence=str(exc))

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

        elif rtype in ("pytest", "pytest_execution", "test_suite_passed", "tests_pass"):
            test_file = params.get("test_file") or params.get("path")
            test_res = self.execute_workspace_tests(workspace_root, test_file=test_file)
            passed = test_res["passed"]
            ev = f"Test command '{test_res['command']}' exited with code {test_res['exit_code']}."
            if passed:
                ev += f"\nStdout: {test_res['stdout'][:200]}"
            else:
                ev += f"\nFailures: {test_res['stdout']}\nErrors: {test_res['stderr']}"
            return VerificationResult(
                rule_type=rtype,
                passed=passed,
                evidence=ev
            )

        elif rtype in ("file_diff_non_empty", "diff_present"):
            file_path = params.get("path")
            if not file_path:
                return VerificationResult(rule_type=rtype, passed=False, evidence="Missing 'path' parameter")
            try:
                real_path = PermissionEngine.validate_path_within_workspace(file_path, workspace_root)
                exists = os.path.isfile(real_path)
                size = os.path.getsize(real_path) if exists else 0
                return VerificationResult(
                    rule_type=rtype,
                    passed=exists and size > 0,
                    evidence=f"File {real_path} exists with non-empty size ({size} bytes)"
                )
            except Exception as e:
                return VerificationResult(rule_type=rtype, passed=False, evidence=str(e))

        # Truthful handling of unknown verification rules: NEVER return passed=True by default!
        return VerificationResult(
            rule_type=rtype,
            passed=False,
            evidence=f"INCONCLUSIVE: Unknown verification rule type '{rtype}'. Automated verification could not be confirmed."
        )

    @staticmethod
    def execute_workspace_tests(workspace_root: str, test_file: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes real test runner (pytest / unittest) in the workspace.
        Captures actual exit code, stdout, and stderr without mocking.
        """
        import subprocess
        import sys

        python_exe = sys.executable
        cmd = [python_exe, "-m", "pytest", "-q"]
        if test_file:
            cmd.append(test_file)

        try:
            res = subprocess.run(
                cmd,
                cwd=workspace_root,
                capture_output=True,
                text=True,
                timeout=30.0
            )
            return {
                "runner": "pytest",
                "exit_code": res.returncode,
                "passed": res.returncode == 0,
                "stdout": res.stdout,
                "stderr": res.stderr,
                "command": " ".join(cmd)
            }
        except subprocess.TimeoutExpired:
            return {
                "runner": "pytest",
                "exit_code": -1,
                "passed": False,
                "stdout": "",
                "stderr": "Test execution timed out after 30 seconds",
                "command": " ".join(cmd)
            }
        except Exception as e:
            try:
                res = subprocess.run(
                    [python_exe, "-m", "unittest", "discover"],
                    cwd=workspace_root,
                    capture_output=True,
                    text=True,
                    timeout=30.0
                )
                return {
                    "runner": "unittest",
                    "exit_code": res.returncode,
                    "passed": res.returncode == 0,
                    "stdout": res.stdout,
                    "stderr": res.stderr,
                    "command": f"{python_exe} -m unittest discover"
                }
            except Exception as final_e:
                return {
                    "runner": "none",
                    "exit_code": -1,
                    "passed": False,
                    "stdout": "",
                    "stderr": f"Failed to execute tests: {final_e}",
                    "command": "none"
                }

# Global singleton verifier
outcome_verifier = OutcomeVerifier()
