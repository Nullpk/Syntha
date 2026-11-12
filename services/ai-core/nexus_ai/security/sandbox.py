import os
import sys
import ast
import tempfile
import subprocess
import logging
from typing import Dict, Any, Tuple, Optional, Set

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

# Dangerous modules blocked in unprivileged sandboxed execution
PROHIBITED_SANDBOX_MODULES = {
    "os",
    "sys",
    "pathlib",
    "shutil",
    "importlib",
    "builtins",
    "io",
    "codecs",
    "pickle",
    "ctypes",
    "subprocess",
    "multiprocessing",
    "socket",
    "http",
    "urllib",
    "requests",
    "httpx",
    "winreg",
    "pty",
    "signal",
    "resource",
}

class WindowsJobObjectLimiter:
    """
    Enforces OS-level memory, process count, and execution boundaries
    using Windows Win32 Job Objects.
    """
    def __init__(self, max_memory_bytes: int = 512 * 1024 * 1024, max_processes: int = 2):
        self.job_handle = None
        self.is_available = False
        if os.name == 'nt':
            try:
                import ctypes
                from ctypes import wintypes

                kernel32 = ctypes.windll.kernel32
                # Create job object
                self.job_handle = kernel32.CreateJobObjectW(None, None)
                if self.job_handle:
                    class IO_COUNTERS(ctypes.Structure):
                        _fields_ = [
                            ("ReadOperationCount", ctypes.c_uint64),
                            ("WriteOperationCount", ctypes.c_uint64),
                            ("OtherOperationCount", ctypes.c_uint64),
                            ("ReadTransferCount", ctypes.c_uint64),
                            ("WriteTransferCount", ctypes.c_uint64),
                            ("OtherTransferCount", ctypes.c_uint64)
                        ]

                    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                        _fields_ = [
                            ("PerProcessUserTimeLimit", ctypes.c_int64),
                            ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD),
                            ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t),
                            ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t),
                            ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)
                        ]

                    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                        _fields_ = [
                            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                            ("IoInfo", IO_COUNTERS),
                            ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryLimit", ctypes.c_size_t),
                            ("PeakJobMemoryLimit", ctypes.c_size_t)
                        ]

                    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
                    JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
                    JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
                    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

                    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                    info.BasicLimitInformation.LimitFlags = (
                        JOB_OBJECT_LIMIT_PROCESS_MEMORY |
                        JOB_OBJECT_LIMIT_JOB_MEMORY |
                        JOB_OBJECT_LIMIT_ACTIVE_PROCESS |
                        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                    )
                    info.ProcessMemoryLimit = max_memory_bytes
                    info.JobMemoryLimit = max_memory_bytes
                    info.BasicLimitInformation.ActiveProcessLimit = max_processes

                    JobObjectExtendedLimitInformation = 9
                    ret = kernel32.SetInformationJobObject(
                        self.job_handle,
                        JobObjectExtendedLimitInformation,
                        ctypes.byref(info),
                        ctypes.sizeof(info)
                    )
                    self.is_available = bool(ret)
            except Exception as e:
                logger.warning(f"Could not initialize Windows Job Object limiter: {e}")
                self.is_available = False

    def assign_process(self, pid: int) -> bool:
        if not self.is_available or not self.job_handle:
            return False
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            PROCESS_SET_QUOTA = 0x0100
            PROCESS_TERMINATE = 0x0001
            h_proc = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
            if h_proc:
                res = kernel32.AssignProcessToJobObject(self.job_handle, h_proc)
                kernel32.CloseHandle(h_proc)
                return bool(res)
        except Exception as e:
            logger.debug(f"Failed to assign process {pid} to Job Object: {e}")
        return False

    def close(self):
        if self.job_handle:
            try:
                import ctypes
                ctypes.windll.kernel32.CloseHandle(self.job_handle)
            except Exception:
                pass
            self.job_handle = None


class IsolatedCodeSandbox:
    """
    Executes code verification inside an isolated, resource-bounded execution sandbox.
    - Strips all API keys, tokens, and secrets from environment.
    - Performs AST security analysis for prohibited system calls/imports.
    - Runs in isolated mode (-I) to prevent user-site package injection or PYTHONPATH hijacking.
    - Binds child process to OS Job Objects on Windows to cap memory (512MB) and process count.
    - Enforces execution timeout with guaranteed cleanup.
    """
    def __init__(self, timeout_seconds: float = 5.0, allow_system_imports: bool = False):
        self.timeout_seconds = timeout_seconds
        self.allow_system_imports = allow_system_imports

    def _get_clean_env(self) -> Dict[str, str]:
        # Minimal environment whitelist
        allowed_keys = {
            "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "PATHEXT",
            "COMSPEC", "HOMEDRIVE", "HOMEPATH"
        }
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed_keys and k not in SENSITIVE_ENV_VARS}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def _inspect_ast_security(self, tree: ast.AST) -> Optional[str]:
        """Validates that candidate code does not import prohibited modules or make unauthorized syscalls."""
        if self.allow_system_imports:
            return None

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split('.')[0]
                    if root_mod in PROHIBITED_SANDBOX_MODULES:
                        return f"Security Policy Violation: Import of prohibited module '{alias.name}' is blocked in sandbox."
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_mod = node.module.split('.')[0]
                    if root_mod in PROHIBITED_SANDBOX_MODULES:
                        return f"Security Policy Violation: From-import of prohibited module '{node.module}' is blocked in sandbox."
            elif isinstance(node, ast.Call):
                # Check for dangerous builtin calls
                if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec", "__import__", "compile", "open"):
                    return f"Security Policy Violation: Invocation of '{node.func.id}()' is prohibited in isolated sandbox."
            elif isinstance(node, ast.Attribute):
                if node.attr in ("__subclasses__", "__globals__", "__builtins__", "__code__", "__closure__"):
                    return f"Security Policy Violation: Access to dunder attribute '{node.attr}' is prohibited in isolated sandbox."
        return None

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

        # 1. AST Static validation and security scan
        try:
            cand_tree = ast.parse(candidate_code)
            sec_err = self._inspect_ast_security(cand_tree)
            if sec_err:
                return False, sec_err

            if verification_code:
                verif_tree = ast.parse(verification_code)
                verif_err = self._inspect_ast_security(verif_tree)
                if verif_err:
                    return False, verif_err
        except SyntaxError as e:
            return False, f"SyntaxError: {str(e)}"

        # 2. Prepare isolated script in temporary directory
        full_script = candidate_code + "\n\n"
        if verification_code:
            full_script += verification_code + "\n"

        with tempfile.TemporaryDirectory(prefix="nexus_sb_") as temp_dir:
            script_path = os.path.join(temp_dir, "sandbox_run.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(full_script)

            clean_env = self._get_clean_env()
            cmd = [sys.executable, "-I", "-s", script_path]

            limiter = WindowsJobObjectLimiter() if os.name == 'nt' else None
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=temp_dir,
                    env=clean_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                if limiter:
                    limiter.assign_process(proc.pid)

                stdout, stderr = proc.communicate(timeout=self.timeout_seconds)

                if proc.returncode == 0:
                    return True, None
                else:
                    err = stderr.strip() or stdout.strip() or f"Process exited with code {proc.returncode}"
                    lines = err.splitlines()
                    last_err = "\n".join(lines[-3:]) if len(lines) > 3 else err
                    return False, last_err
            except subprocess.TimeoutExpired:
                if proc:
                    proc.kill()
                return False, f"Execution timed out after {self.timeout_seconds}s"
            except Exception as e:
                logger.error(f"Sandbox runner error: {e}")
                return False, f"Sandbox execution error: {str(e)}"
            finally:
                if limiter:
                    limiter.close()
    async def execute(self, code: str, workspace_root: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes code asynchronously inside the isolated sandbox.
        Returns a dict with success, stdout, stderr, and exit_code.
        """
        import asyncio
        if not code or not code.strip():
            return {"success": False, "error": "Empty code provided", "stdout": "", "stderr": ""}

        # 1. AST scan
        try:
            tree = ast.parse(code)
            sec_err = self._inspect_ast_security(tree)
            if sec_err:
                return {"success": False, "error": sec_err, "stdout": "", "stderr": sec_err}
        except SyntaxError as e:
            return {"success": False, "error": f"SyntaxError: {str(e)}", "stdout": "", "stderr": str(e)}

        run_dir = workspace_root if workspace_root and os.path.isdir(workspace_root) else None

        def _run():
            with tempfile.TemporaryDirectory(prefix="nexus_sb_", dir=run_dir) as temp_dir:
                script_path = os.path.join(temp_dir, "run.py")
                with open(script_path, "w", encoding="utf-8") as f:
                    f.write(code)

                clean_env = self._get_clean_env()
                cmd = [sys.executable, "-I", "-s", script_path]
                limiter = WindowsJobObjectLimiter() if os.name == 'nt' else None
                try:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=run_dir or temp_dir,
                        env=clean_env,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                    if limiter:
                        limiter.assign_process(proc.pid)
                    stdout, stderr = proc.communicate(timeout=self.timeout_seconds)
                    return {
                        "success": proc.returncode == 0,
                        "exit_code": proc.returncode,
                        "stdout": stdout,
                        "stderr": stderr,
                        "error": stderr.strip() if proc.returncode != 0 else None
                    }
                except subprocess.TimeoutExpired:
                    if proc:
                        proc.kill()
                    return {"success": False, "exit_code": -1, "stdout": "", "stderr": f"Execution timed out after {self.timeout_seconds}s", "error": "Timeout"}
                finally:
                    if limiter:
                        limiter.close()

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _run)

sandbox_runner = IsolatedCodeSandbox()
PythonSandbox = IsolatedCodeSandbox
