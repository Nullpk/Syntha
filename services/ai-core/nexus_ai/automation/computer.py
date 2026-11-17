import os
import shlex
import shutil
import asyncio
import time
import glob
import subprocess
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

    def find_windows_executable(self, name: str) -> Optional[str]:
        """Auto-discovers installed Windows application executables outside system PATH."""
        # 1. Direct which or PATH check
        w = shutil.which(name) or shutil.which(f"{name}.exe")
        if w:
            return w

        low = name.lower().strip().replace(".exe", "").replace('"', '').replace("'", "")

        # 2. Known common application paths
        app_patterns = {
            "blender": [
                r"C:\Program Files\Blender Foundation\*\blender.exe",
                r"C:\Program Files\*\blender.exe",
                r"C:\Program Files (x86)\Blender Foundation\*\blender.exe"
            ],
            "rhino": [
                r"C:\Program Files\Rhino *\System\Rhino.exe",
                r"C:\Program Files (x86)\Rhino *\System\Rhino.exe"
            ],
            "chrome": [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
            ],
            "code": [
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
                r"C:\Program Files\Microsoft VS Code\Code.exe"
            ],
            "vscode": [
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
                r"C:\Program Files\Microsoft VS Code\Code.exe"
            ],
            "cursor": [
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\cursor\Cursor.exe")
            ],
            "freecad": [
                r"C:\Program Files\FreeCAD *\bin\FreeCAD.exe",
                r"C:\Program Files (x86)\FreeCAD *\bin\FreeCAD.exe"
            ],
            "notepad++": [
                r"C:\Program Files\Notepad++\notepad++.exe",
                r"C:\Program Files (x86)\Notepad++\notepad++.exe"
            ]
        }

        if low in app_patterns:
            for pattern in app_patterns[low]:
                matches = glob.glob(pattern)
                if matches:
                    return sorted(matches, reverse=True)[0]

        # 3. Windows Registry App Paths (HKLM & HKCU)
        if os.name == 'nt':
            try:
                import winreg
                for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths") as key:
                            num_subkeys = winreg.QueryInfoKey(key)[0]
                            for i in range(num_subkeys):
                                subkey_name = winreg.EnumKey(key, i)
                                if subkey_name.lower().replace(".exe", "") == low:
                                    with winreg.OpenKey(key, subkey_name) as subkey:
                                        val, _ = winreg.QueryValueEx(subkey, "")
                                        clean_val = val.strip('\"') if val else None
                                        if clean_val and os.path.exists(clean_val):
                                            return clean_val
                    except Exception:
                        pass
            except Exception:
                pass

        # 4. Search Start Menu shortcuts
        if os.name == 'nt':
            try:
                start_menu_dirs = [
                    r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
                    os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")
                ]
                for sdir in start_menu_dirs:
                    if os.path.isdir(sdir):
                        for root_dir, _, files in os.walk(sdir):
                            for file in files:
                                if file.lower().endswith(".lnk") and low in file.lower():
                                    return os.path.join(root_dir, file)
            except Exception:
                pass

        return None

    async def launch_app(
        self,
        app_name: str,
        file_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """Launches an installed desktop application detached from the backend server."""
        raw_name = app_name.strip()
        exe = self.find_windows_executable(raw_name) if os.name == 'nt' else (shutil.which(raw_name) or raw_name)

        try:
            if exe and exe.lower().endswith(".lnk"):
                os.startfile(exe)
                return {
                    "status": "success",
                    "app": app_name,
                    "shortcut": exe,
                    "message": f"Successfully launched {app_name} via shortcut ({exe})"
                }
            elif exe and os.path.exists(exe):
                args = [exe]
                if file_path:
                    args.append(file_path)
                if os.name == 'nt':
                    DETACHED_PROCESS = 0x00000008
                    subprocess.Popen(args, creationflags=DETACHED_PROCESS, close_fds=True)
                else:
                    subprocess.Popen(args, start_new_session=True)
                return {
                    "status": "success",
                    "app": app_name,
                    "executable": exe,
                    "message": f"Successfully launched {app_name} ({exe})"
                }
            else:
                if any(ch in raw_name for ch in ('"', '&', '|', ';', '>', '<', '`', '$', '\n', '\r')):
                    return {
                        "status": "error",
                        "app": app_name,
                        "error": "Invalid characters in application name.",
                        "message": f"Blocked launch of '{app_name}' due to unsafe shell characters."
                    }
                if file_path and any(ch in file_path for ch in ('"', '&', '|', ';', '>', '<', '`', '$', '\n', '\r')):
                    return {
                        "status": "error",
                        "app": app_name,
                        "error": "Invalid characters in file path.",
                        "message": f"Blocked launch of '{app_name}' due to unsafe shell characters in file_path."
                    }
                if os.name == 'nt':
                    launch_args = ["cmd", "/c", "start", "", raw_name]
                    if file_path:
                        launch_args.append(file_path)
                    subprocess.Popen(launch_args, creationflags=0x00000008, close_fds=True)
                    return {
                        "status": "success",
                        "app": app_name,
                        "message": f"Successfully launched {app_name}"
                    }
                cmd = f'"{raw_name}"'
                if file_path:
                    cmd += f' "{file_path}"'
                return await self.execute_shell(cmd)
        except Exception as e:
            return {
                "status": "error",
                "app": app_name,
                "error": str(e),
                "message": f"Failed to launch {app_name}: {str(e)}"
            }

    async def execute_shell(
        self,
        command: str,
        cwd: Optional[str] = None,
        timeout: float = 20.0,
        session_id: str = "default",
        mode: ExecutionMode = ExecutionMode.SUPERVISED,
        workspace_root: Optional[str] = None
    ) -> Dict[str, Any]:
        start_time = time.time()
        raw_cmd = command.strip()

        # 1. Validate working directory
        work_dir = os.path.realpath(cwd) if cwd else os.path.realpath(workspace_root or self.policy.allowed_workspaces[0])
        cwd_allowed = False
        if workspace_root:
            try:
                SecurityPolicy.validate_path_within_workspace(work_dir, workspace_root)
                cwd_allowed = True
            except PermissionError:
                cwd_allowed = False
        else:
            cwd_allowed = self.policy.validate_path_in_workspace(work_dir)
        if not cwd_allowed:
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

        executable = shutil.which(tokens[0])
        resolved_app = None
        if not executable and os.name == 'nt':
            target = tokens[1] if (tokens[0].lower() in ("start", "open") and len(tokens) > 1) else tokens[0]
            resolved_app = self.find_windows_executable(target)

        if resolved_app:
            remaining_tokens = tokens[2:] if (tokens[0].lower() in ("start", "open") and len(tokens) > 1) else tokens[1:]
            args = [resolved_app] + remaining_tokens
            try:
                if resolved_app.lower().endswith(".lnk"):
                    os.startfile(resolved_app)
                else:
                    DETACHED_PROCESS = 0x00000008
                    subprocess.Popen(args, creationflags=DETACHED_PROCESS, close_fds=True)
                duration_ms = round((time.time() - start_time) * 1000, 2)
                self.audit.log_event(
                    "shell_executed",
                    "execute_shell",
                    tier.value,
                    "success",
                    {"command": raw_cmd, "resolved_app": resolved_app, "exit_code": 0, "duration_ms": duration_ms},
                    session_id
                )
                return {
                    "status": "success",
                    "exit_code": 0,
                    "stdout": f"Application '{target}' launched successfully: {resolved_app}",
                    "stderr": "",
                    "duration_ms": duration_ms
                }
            except Exception:
                executable = resolved_app
        elif not executable:
            executable = tokens[0]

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
        workspace_root: Optional[str] = None,
        mode: ExecutionMode = ExecutionMode.SUPERVISED
    ) -> Dict[str, Any]:
        res = await self.execute_shell(
            command=command,
            cwd=working_directory or workspace_root,
            timeout=timeout,
            mode=mode,
            workspace_root=workspace_root
        )
        return res

computer_control = ComputerControl()
