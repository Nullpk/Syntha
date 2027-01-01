from enum import Enum
import os
import re
from typing import List, Optional, Set

class ActionTier(str, Enum):
    READ_ONLY = "read_only"
    LOW_RISK_WRITE = "low_risk_write"
    SENSITIVE = "sensitive"
    HIGH_RISK = "high_risk"

    @classmethod
    def from_str(cls, val: str) -> "ActionTier":
        if isinstance(val, cls):
            return val
        v = str(val).lower().replace("-", "_")
        for member in cls:
            if member.value == v or member.name.lower() == v:
                return member
        return cls.SENSITIVE

class AgentExecutionMode(str, Enum):
    ASSIST = "assist"
    SUPERVISED = "supervised"
    AUTONOMOUS_SCOPED = "autonomous_scoped"
    TRAINING_OBSERVATION = "training_observation"

ExecutionMode = AgentExecutionMode

class SecurityPolicy:
    """
    Central security policy governing filesystem access, command validation,
    and permission tier classification.
    """
    def __init__(
        self,
        allowed_workspaces: Optional[List[str]] = None,
        auto_approve_tiers: Optional[List[ActionTier]] = None
    ):
        self.has_explicit_workspaces: bool = bool(allowed_workspaces)
        self.allowed_workspaces: List[str] = [
            os.path.abspath(w) for w in (allowed_workspaces or [os.getcwd()])
        ]
        self.auto_approve_tiers: List[ActionTier] = auto_approve_tiers if auto_approve_tiers is not None else [
            ActionTier.READ_ONLY, ActionTier.LOW_RISK_WRITE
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
            real_target = os.path.realpath(target_path)
            for workspace in self.allowed_workspaces:
                real_workspace = os.path.realpath(workspace)
                common = os.path.commonpath([real_target, real_workspace])
                if common == real_workspace:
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

        # Reject/elevate shell chaining or redirection operators outside quotes to prevent READ_ONLY tier bypass
        unquoted = re.sub(r'"[^"]*"|\'[^\']*\'', ' ', cmd_str)
        if any(op in unquoted for op in ("&&", "||", ";", "|", ">", "<", "`", "$(", "\n", "\r")):
            return ActionTier.HIGH_RISK

        tokens = cmd_str.split()
        if not tokens:
            return ActionTier.READ_ONLY

        base_cmd = os.path.basename(tokens[0]).lower()
        if base_cmd.endswith((".exe", ".cmd", ".bat")):
            base_cmd = base_cmd.rsplit(".", 1)[0]

        # Read-only inspection tools
        if base_cmd in {"ls", "dir", "cat", "echo", "pwd", "grep", "findstr"}:
            return ActionTier.READ_ONLY
        if base_cmd == "git" and len(tokens) > 1 and tokens[1].lower() in {"log", "status", "diff", "show"}:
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

    def requires_approval_for_tier(self, tier: ActionTier) -> bool:
        """Return True if the specified tier requires approval under this policy."""
        tier_enum = ActionTier.from_str(tier)
        return tier_enum not in self.auto_approve_tiers

    @staticmethod
    def validate_path_within_workspace(target_path: str, workspace_root: Optional[str] = None) -> str:
        """
        Validate that target_path resolves strictly inside workspace_root (or cwd),
        or within user profile directories (e.g. AppData, configurations).
        Returns the resolved absolute path, or raises PermissionError on malicious escape.
        """
        root = os.path.realpath(workspace_root or os.getcwd())
        # Normalize MSYS/POSIX-style Windows drive paths like '/C/Users/...' -> 'C:\Users\...'
        if os.name == "nt" and isinstance(target_path, str):
            m_drive = re.match(r"^/([A-Za-z])/(.*)$", target_path)
            if m_drive:
                target_path = f"{m_drive.group(1).upper()}:/{m_drive.group(2)}"
        raw_target = os.path.join(root, target_path) if not os.path.isabs(target_path) else target_path
        real_target = os.path.realpath(raw_target)
        try:
            common = os.path.commonpath([real_target, root])
            if common == root:
                return real_target
            # When explicit workspace_root is provided, enforce strict boundary (no user profile escape)
            if workspace_root is not None:
                raise PermissionError(f"Access denied: '{target_path}' escapes workspace boundary '{root}'.")
            # Only if no explicit workspace was specified, permit paths located within the current user profile
            user_home = os.path.realpath(os.path.expanduser("~"))
            if os.path.commonpath([real_target, user_home]) == user_home:
                return real_target
            raise PermissionError(f"Access denied: '{target_path}' escapes workspace boundary '{root}'.")
        except ValueError:
            raise PermissionError(f"Access denied: '{target_path}' is on a different drive than '{root}'.")

PermissionTier = ActionTier
ExecutionPolicy = SecurityPolicy
SecurityEngine = SecurityPolicy
