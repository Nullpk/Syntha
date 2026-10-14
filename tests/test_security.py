import os
import sys
import pytest

# Ensure nexus_ai is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core")))

from nexus_ai.security.policy import SecurityPolicy, ActionTier
from nexus_ai.security.audit import AuditLogger
from nexus_ai.security.auth import AuthManager
from nexus_ai.security.permissions import PermissionManager, ExecutionMode

def test_workspace_path_validation(tmp_path):
    workspace = str(tmp_path / "workspace")
    outside = str(tmp_path / "outside")
    os.makedirs(workspace, exist_ok=True)
    os.makedirs(outside, exist_ok=True)

    policy = SecurityPolicy(allowed_workspaces=[workspace])
    
    # Valid paths inside workspace
    assert policy.validate_path_in_workspace(os.path.join(workspace, "file.txt")) is True
    assert policy.validate_path_in_workspace(os.path.join(workspace, "subdir", "subfile.txt")) is True
    
    # Invalid path traversal attacks
    assert policy.validate_path_in_workspace(os.path.join(workspace, "..", "outside", "evil.txt")) is False
    assert policy.validate_path_in_workspace(outside) is False
    assert policy.validate_path_in_workspace("/etc/passwd") is False

def test_command_tier_classification():
    policy = SecurityPolicy()

    # Read-only
    assert policy.classify_command("ls -la") == ActionTier.READ_ONLY
    assert policy.classify_command("dir") == ActionTier.READ_ONLY
    assert policy.classify_command("echo hello") == ActionTier.READ_ONLY

    # Low risk write
    assert policy.classify_command("mkdir new_dir") == ActionTier.LOW_RISK_WRITE
    assert policy.classify_command("python script.py") == ActionTier.LOW_RISK_WRITE

    # Sensitive (package management, git pushes)
    assert policy.classify_command("pip install requests") == ActionTier.SENSITIVE
    assert policy.classify_command("npm install") == ActionTier.SENSITIVE
    assert policy.classify_command("git push origin main") == ActionTier.SENSITIVE

    # High risk (destructive deletions, system commands)
    assert policy.classify_command("rm -rf /") == ActionTier.HIGH_RISK
    assert policy.classify_command("del /f /q C:\\Windows") == ActionTier.HIGH_RISK
    assert policy.classify_command("format C:") == ActionTier.HIGH_RISK

def test_audit_logger_secret_redaction(tmp_path):
    log_dir = str(tmp_path / "logs")
    logger = AuditLogger(log_dir=log_dir)

    raw_command = "curl -H 'Authorization: Bearer sk-ant-api03-abcdef1234567890123456' https://api.anthropic.com"
    event = logger.log_event(
        event_type="test_exec",
        tool_name="curl",
        tier="sensitive",
        status="success",
        details={"command": raw_command}
    )

    # Verify secret is redacted in output
    assert "sk-ant-api03-abcdef1234567890123456" not in event["details"]["command"]
    assert "***REDACTED***" in event["details"]["command"]

def test_auth_manager_verification(tmp_path):
    secret_file = str(tmp_path / ".secret")
    auth = AuthManager(secret_path=secret_file)

    token = auth.token
    assert len(token) >= 32

    # Verification checks
    assert auth.verify_token(token) is True
    assert auth.verify_token("invalid_token_12345") is False
    assert auth.verify_token("") is False
    assert auth.verify_token(None) is False

def test_permission_modes_and_approval():
    policy = SecurityPolicy()
    pm = PermissionManager(policy=policy)

    # Read-only is always authorized in all modes
    auth_ro = pm.check_authorization("read_file", ActionTier.READ_ONLY, mode=ExecutionMode.ASSIST)
    assert auth_ro["authorized"] is True

    # Assist mode blocks execution
    auth_write = pm.check_authorization("write_file", ActionTier.LOW_RISK_WRITE, mode=ExecutionMode.ASSIST)
    assert auth_write["authorized"] is False
    assert auth_write["requires_approval"] is True

    # Supervised mode permits low risk, requests approval for sensitive
    auth_sup_low = pm.check_authorization("write_file", ActionTier.LOW_RISK_WRITE, mode=ExecutionMode.SUPERVISED)
    assert auth_sup_low["authorized"] is True

    auth_sup_sens = pm.check_authorization("git_push", ActionTier.SENSITIVE, mode=ExecutionMode.SUPERVISED)
    assert auth_sup_sens["authorized"] is False
    assert auth_sup_sens["requires_approval"] is True
    assert "approval_id" in auth_sup_sens

    # Resolving approval
    approval_id = auth_sup_sens["approval_id"]
    res = pm.resolve_approval(approval_id, approved=True)
    assert res is True
    assert approval_id not in pm.pending_approvals

def test_origin_allowlist_validation(tmp_path):
    secret_file = str(tmp_path / ".secret")
    auth = AuthManager(secret_path=secret_file)

    # Legitimate origins
    assert auth.validate_origin("http://127.0.0.1:8000") is True
    assert auth.validate_origin("http://localhost:5173") is True
    assert auth.validate_origin("tauri://localhost") is True
    assert auth.validate_origin("https://tauri.localhost") is True

    # Malicious lookalikes and external origins must be rejected
    assert auth.validate_origin("http://localhost.evil.com") is False
    assert auth.validate_origin("http://127.0.0.1.attacker.io") is False
    assert auth.validate_origin("https://evil.com") is False
    assert auth.validate_origin("http://127.0.0.1:9999") is False
    assert auth.validate_origin("not_a_valid_url") is False

def test_credential_manager_display_hints(tmp_path):
    from nexus_ai.security.credentials import CredentialManager

    storage_dir = str(tmp_path / "creds")
    mgr = CredentialManager(storage_dir=storage_dir)


    # Set real secret
    mgr.set_credential("openai", "sk-proj-1234567890abcdef1234")

    # Get status
    status = mgr.get_provider_status()
    assert status["openai"]["configured"] is True
    assert status["openai"]["status"] == "CONNECTED"
    # Never return full secret in display hint!
    assert status["openai"]["display_hint"] == "••••1234"
    assert "sk-proj-1234567890abcdef1234" not in str(status)

