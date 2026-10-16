import os
import sys
import ast
import tempfile
import subprocess
import logging
from typing import Dict, Any, Tuple, Optional

logger = logging.getLogger("nexus.security.sandbox")

# Environment variables that must NEVER be passed to sandboxed execution
SENSITIVE_ENV_VARS = {
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "NEXUS_SESSION_SECRET",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "GITHUB_TOKEN",
    "HF_TOKEN"
}

class IsolatedCodeSandbox:
    """
    Executes code verification inside an isolated, resource-bounded child process.
    - Strips all API keys and credentials from environment.
    - Runs in isolated mode (-I) to prevent user-site package injection or PYTHONPATH hijacking.
    - Enforces execution timeout.
    - Uses temporary isolated directory with guaranteed cleanup.
    """
    def __init__(self, timeout_seconds: float = 5.0):
        self.timeout_seconds = timeout_seconds

    def _get_clean_env(self) -> Dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k not in SENSITIVE_ENV_VARS}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return env

    def execute_and_verify(
        self,
        candidate_code: str,
        verification_code: Optional[str] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Executes candidate code and optional verification/unit test code in isolation.
        Returns (success: bool, error_message: Optional[str]).
        """
        if not candidate_code or not candidate_code.strip():
            return False, "Empty code provided"

        # 1. AST Static validation
        try:
            ast.parse(candidate_code)
            if verification_code:
                ast.parse(verification_code)
        except SyntaxError as e:
            return False, f"SyntaxError: {str(e)}"

        # 2. Prepare isolated script in temporary directory
        full_script = candidate_code + "\n\n"
        if verification_code:
            full_script += verification_code + "\n"

        with tempfile.TemporaryDirectory() as temp_dir:
            script_path = os.path.join(temp_dir, "sandbox_run.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(full_script)

            clean_env = self._get_clean_env()
            cmd = [sys.executable, "-I", "-s", script_path]

            try:
                proc = subprocess.run(
                    cmd,
                    cwd=temp_dir,
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds
                )
                if proc.returncode == 0:
                    return True, None
                else:
                    err = proc.stderr.strip() or proc.stdout.strip() or f"Process exited with code {proc.returncode}"
                    # Keep error concise
                    lines = err.splitlines()
                    last_err = "\n".join(lines[-3:]) if len(lines) > 3 else err
                    return False, last_err
            except subprocess.TimeoutExpired:
                return False, f"Execution timed out after {self.timeout_seconds}s"
            except Exception as e:
                logger.error(f"Sandbox runner error: {e}")
                return False, f"Sandbox execution error: {str(e)}"

sandbox_runner = IsolatedCodeSandbox()
