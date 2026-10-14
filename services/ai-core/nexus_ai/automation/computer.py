import os
import shlex
import shutil
import asyncio
import time
from typing import Dict, Any, Optional, List
from nexus_ai.security.policy import SecurityPolicy, ActionTier
from nexus_ai.security.permissions import PermissionManager, ExecutionMode
from nexus_ai.security.audit import AuditLogger

class ComputerControl:
    """
    Secure desktop and shell execution service with permission tiers,
    workspace isolation, argument splitting, and audit logging.
    """
    def __init__(
        self,
        policy: Optional[SecurityPolicy] = None,
        permission_manager: Optional[PermissionManager] = None,
        audit_logger: Optional[AuditLogger] = None
    ):
        self.policy = policy or SecurityPolicy()
        self.audit = audit_logger or AuditLogger()
        self.permission_manager = permission_manager or PermissionManager(self.policy, self.audit)

    async def execute_shell(
        self,
        command: str,
        cwd: Optional[str] = None,
        timeout: float = 20.0,
        session_id: str = "default",
        mode: ExecutionMode = ExecutionMode.SUPERVISED
    ) -> Dict[str, Any]:
        start_time = time.time()
        raw_cmd = command.strip()

        # 1. Validate working directory
        work_dir = os.path.abspath(cwd) if cwd else self.policy.allowed_workspaces[0]
        if not self.policy.validate_path_in_workspace(work_dir):
            self.audit.log_event("shell_blocked", "execute_shell", ActionTier.HIGH_RISK.value, "unauthorized_cwd", {"cwd": work_dir}, session_id)
            return {
                "status": "error",
                "error": f"Working directory '{work_dir}' is outside authorized workspaces.",
                "exit_code": -1,
                "stdout": "",
                "stderr": "Access denied: Unauthorized working directory."
            }

        # 2. Classify security tier
        tier = self.policy.classify_command(raw_cmd)

        # 3. Check authorization
        auth_check = self.permission_manager.check_authorization(
            tool_name="execute_shell",
            tier=tier,
            mode=mode,
            session_id=session_id,
            context={"command": raw_cmd, "cwd": work_dir}
        )

        if not auth_check["authorized"]:
            return {
                "status": "blocked",
                "tier": tier.value,
                "requires_approval": auth_check.get("requires_approval", False),
                "approval_id": auth_check.get("approval_id"),
                "error": auth_check.get("reason", "Action blocked by security policy."),
                "exit_code": -1,
                "stdout": "",
                "stderr": auth_check.get("reason", "Action blocked by security policy.")
            }

        # 4. Parse executable and arguments (Windows / POSIX compatible)
        try:
            tokens = shlex.split(raw_cmd, posix=(os.name != 'nt'))
        except Exception:
            tokens = raw_cmd.split()

        if not tokens:
            return {"status": "error", "error": "Empty command", "exit_code": -1, "stdout": "", "stderr": ""}

        executable = shutil.which(tokens[0]) or tokens[0]

        # 5. Execute with controlled shell usage for builtins/pipelines
        try:
            windows_builtins = {
                "start", "echo", "dir", "type", "cls", "cd", "set", "copy",
                "del", "ren", "md", "rd", "ver", "cmd", "explorer", "powershell"
            }
            is_win_builtin = os.name == 'nt' and tokens[0].lower() in windows_builtins
            use_shell = is_win_builtin or any(op in raw_cmd for op in ["|", "&&", "||", ">", "<", ";"])

            # Handle special case: 'start chrome' or 'start browser' on Windows
            if os.name == 'nt' and tokens[0].lower() == "start":
                use_shell = True

            if use_shell:
                proc = await asyncio.create_subprocess_shell(
                    raw_cmd,
                    cwd=work_dir,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
            else:
                proc = await asyncio.create_subprocess_exec(
                    executable,
                    *tokens[1:],
                    cwd=work_dir,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )

            stdout_data, stderr_data = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout
            )
            duration_ms = round((time.time() - start_time) * 1000, 2)
            stdout_str = stdout_data.decode(errors="replace")
            stderr_str = stderr_data.decode(errors="replace")

            result_status = "success" if proc.returncode == 0 else "failed"

            self.audit.log_event(
                "shell_executed",
                "execute_shell",
                tier.value,
                result_status,
                {"command": raw_cmd, "exit_code": proc.returncode, "duration_ms": duration_ms},
                session_id
            )

            return {
                "status": result_status,
                "exit_code": proc.returncode,
                "stdout": stdout_str,
                "stderr": stderr_str,
                "duration_ms": duration_ms
            }

        except asyncio.TimeoutError:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            try:
                proc.kill()
            except Exception:
                pass
            self.audit.log_event(
                "shell_timeout",
                "execute_shell",
                tier.value,
                "timeout",
                {"command": raw_cmd, "timeout": timeout},
                session_id
            )
            return {
                "status": "timeout",
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Command timed out after {timeout} seconds.",
                "duration_ms": duration_ms
            }
        except Exception as e:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            self.audit.log_event(
                "shell_error",
                "execute_shell",
                tier.value,
                "error",
                {"command": raw_cmd, "error": str(e)},
                session_id
            )
            return {
                "status": "error",
                "exit_code": -1,
                "stdout": "",
                "stderr": str(e),
                "duration_ms": duration_ms
            }

    async def read_file(self, filepath: str, session_id: str = "default") -> Dict[str, Any]:
        """
        Safely reads file contents within workspace bounds.
        """
        abs_path = os.path.abspath(filepath)
        if not self.policy.validate_path_in_workspace(abs_path):
            self.audit.log_event("file_blocked", "read_file", ActionTier.READ_ONLY.value, "traversal_rejected", {"path": abs_path}, session_id)
            return {"status": "error", "error": f"Path '{filepath}' is outside authorized workspaces."}

        if not os.path.exists(abs_path):
            return {"status": "error", "error": f"File '{filepath}' not found."}

        if not os.path.isfile(abs_path):
            return {"status": "error", "error": f"Path '{filepath}' is a directory, not a file."}

        try:
            with open(abs_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()
            self.audit.log_event("file_read", "read_file", ActionTier.READ_ONLY.value, "success", {"path": abs_path, "bytes": len(content)}, session_id)
            return {"status": "success", "content": content, "path": abs_path}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    async def write_file(
        self,
        filepath: str,
        content: str,
        session_id: str = "default",
        mode: ExecutionMode = ExecutionMode.SUPERVISED
    ) -> Dict[str, Any]:
        """
        Safely writes file content within workspace bounds.
        """
        abs_path = os.path.abspath(filepath)
        if not self.policy.validate_path_in_workspace(abs_path):
            self.audit.log_event("file_blocked", "write_file", ActionTier.LOW_RISK_WRITE.value, "traversal_rejected", {"path": abs_path}, session_id)
            return {"status": "error", "error": f"Path '{filepath}' is outside authorized workspaces."}

        auth_check = self.permission_manager.check_authorization(
            tool_name="write_file",
            tier=ActionTier.LOW_RISK_WRITE,
            mode=mode,
            session_id=session_id,
            context={"path": abs_path}
        )

        if not auth_check["authorized"]:
            return {
                "status": "blocked",
                "tier": ActionTier.LOW_RISK_WRITE.value,
                "error": auth_check.get("reason", "Write action blocked by security policy.")
            }

        try:
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, 'w', encoding='utf-8') as f:
                f.write(content)
            self.audit.log_event("file_written", "write_file", ActionTier.LOW_RISK_WRITE.value, "success", {"path": abs_path, "bytes": len(content)}, session_id)
            return {"status": "success", "path": abs_path, "bytes_written": len(content)}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    async def run_command(
        self,
        command: str,
        working_directory: Optional[str] = None,
        timeout: int = 30,
        workspace_root: Optional[str] = None
    ) -> Dict[str, Any]:
        if workspace_root:
            self.policy.add_workspace(workspace_root)
        res = await self.execute_shell(
            command=command,
            cwd=working_directory or workspace_root,
            timeout=timeout,
            mode=ExecutionMode.AUTONOMOUS_SCOPED
        )
        return res

computer_control = ComputerControl()
