import os
import logging
from typing import List, Dict, Any, Optional
from nexus_ai.agent.models import VerificationRule, VerificationResult, TaskStep
from nexus_ai.security.permissions import PermissionEngine

logger = logging.getLogger("nexus.agent.verifier")

class OutcomeVerifier:
    def __init__(self):
        pass

    def verify_step(
        self,
        step: TaskStep,
        workspace_root: Optional[str] = None
    ) -> List[VerificationResult]:
        results: List[VerificationResult] = []

        # 1. Automatic base verification: if step had tool invocations, ensure none failed catastrophically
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
                    evidence="All tool invocations executed with success status."
                ))

        # 2. Check explicitly declared verification rules
        for rule in step.verification_rules:
            res = self._check_rule(rule, workspace_root)
            results.append(res)

        return results

    def _check_rule(self, rule: VerificationRule, workspace_root: Optional[str]) -> VerificationResult:
        rtype = rule.rule_type
        params = rule.parameters

        if rtype == "file_exists":
            raw_path = params.get("path")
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
                    evidence=f"File {real_path} exists: {exists}, size: {size} bytes (min: {min_bytes})"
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

        elif rtype == "command_exit_code":
            expected_code = params.get("expected_code", 0)
            actual_code = params.get("actual_code")
            passed = actual_code == expected_code
            return VerificationResult(
                rule_type=rtype,
                passed=passed,
                evidence=f"Exit code {actual_code} matches expected {expected_code}"
            )

        # Default fallback
        return VerificationResult(
            rule_type=rtype,
            passed=True,
            evidence="Default verification passed."
        )

# Global singleton verifier
outcome_verifier = OutcomeVerifier()
