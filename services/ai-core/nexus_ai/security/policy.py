from enum import Enum
import os
import re
from typing import List, Optional, Set

class ActionTier(str, Enum):
    READ_ONLY = "read_only"
    LOW_RISK_WRITE = "low_risk_write"
    SENSITIVE = "sensitive"
    HIGH_RISK = "high_risk"

class SecurityPolicy:
    """
    Central security policy governing filesystem access, command validation,
    and permission tier classification.
    """
    def __init__(self, allowed_workspaces: Optional[List[str]] = None):
        self.allowed_workspaces: List[str] = [
            os.path.abspath(w) for w in (allowed_workspaces or [os.getcwd()])
        ]
        # Common dangerous command patterns (regex)
        self.destructive_patterns = [
            re.compile(r"\brm\s+-[rf]{1,2}\s+[/~]", re.IGNORECASE),
            re.compile(r"\bdel\s+/[sfq]\s+[c-z]:\\windows", re.IGNORECASE),
            re.compile(r"\bformat\s+[a-z]:", re.IGNORECASE),
            re.compile(r"\bmkfs\b", re.IGNORECASE),
            re.compile(r"\bdd\s+if=", re.IGNORECASE),
            re.compile(r":\(\)\{\s*:\|:&\s*\};:", re.IGNORECASE), # fork bomb
            re.compile(r"\bshutdown\b", re.IGNORECASE),
        ]
        
        # Commands classified as Sensitive
        self.sensitive_commands = {
            "git", "npm", "pip", "cargo", "curl", "wget", "ssh", "scp", "apt", "brew"
        }

    def add_workspace(self, workspace_path: str):
        abs_path = os.path.abspath(workspace_path)
        if abs_path not in self.allowed_workspaces:
            self.allowed_workspaces.append(abs_path)

    def validate_path_in_workspace(self, target_path: str) -> bool:
        """
        Validates that target_path resides strictly within one of the approved workspaces.
        Prevents directory traversal (e.g. ../../Windows).
        """
        try:
            abs_target = os.path.abspath(target_path)
            for workspace in self.allowed_workspaces:
                # Check if abs_target is within workspace
                common = os.path.commonpath([abs_target, workspace])
                if common == workspace:
                    return True
            return False
        except Exception:
            return False

    def classify_command(self, command: str) -> ActionTier:
        """
        Determines the security tier for a shell command.
        """
        cmd_str = command.strip()
        
        # Check for catastrophic/destructive patterns
        for pattern in self.destructive_patterns:
            if pattern.search(cmd_str):
                return ActionTier.HIGH_RISK

        tokens = cmd_str.split()
        if not tokens:
            return ActionTier.READ_ONLY

        base_cmd = os.path.basename(tokens[0]).lower()
        if base_cmd.endswith((".exe", ".cmd", ".bat")):
            base_cmd = base_cmd.rsplit(".", 1)[0]

        # Read-only inspection tools
        if base_cmd in {"ls", "dir", "cat", "echo", "pwd", "grep", "findstr", "git log", "git status"}:
            return ActionTier.READ_ONLY

        # Sensitive developer operations (network, package managers, git commit/push)
        if base_cmd in self.sensitive_commands or any(sub in cmd_str for sub in ["git push", "git commit", "pip install", "npm install"]):
            return ActionTier.SENSITIVE

        # File creation/manipulation
        if base_cmd in {"touch", "mkdir", "cp", "copy", "mv", "move", "python", "node"}:
            return ActionTier.LOW_RISK_WRITE

        # Destructive deletions
        if base_cmd in {"rm", "del", "erase", "rmdir"}:
            return ActionTier.HIGH_RISK

        return ActionTier.SENSITIVE
