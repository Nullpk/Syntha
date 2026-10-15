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

def test_token_rotation_and_revocation(tmp_path):
    secret_file = str(tmp_path / ".session_secret")
    auth = AuthManager(secret_path=secret_file)
    original_tok = auth.token

    # 1. Rotate
    new_tok = auth.rotate_token()
    assert new_tok != original_tok
    assert auth.verify_token(new_tok) is True
    assert auth.verify_token(original_tok) is False

    # 2. Revoke
    auth.revoke_token()
    assert auth.verify_token(new_tok) is False
    assert auth.verify_token(original_tok) is False

def test_encrypted_vault_and_sanitization(tmp_path, monkeypatch):
    import json
    from nexus_ai.security.credentials import CredentialManager

    # Ensure host environment variables do not leak into credential vault test
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    storage_dir = str(tmp_path / "vault_storage")
    legacy_file = os.path.join(storage_dir, "vault.json")
    os.makedirs(storage_dir, exist_ok=True)

    # 1. Simulate legacy unencrypted file
    with open(legacy_file, "w", encoding="utf-8") as f:
        json.dump({"openai": "sk-proj-supersecretkey12345"}, f)

    mgr = CredentialManager(storage_dir=storage_dir)

    # Legacy file must be securely wiped and deleted
    assert not os.path.exists(legacy_file), "Legacy plaintext vault.json must be wiped and unlinked"
    assert mgr.get_credential("openai") == "sk-proj-supersecretkey12345"

    # Encrypted vault must exist and NOT contain plaintext secret
    enc_file = os.path.join(storage_dir, "vault.enc")
    assert os.path.exists(enc_file)
    with open(enc_file, "rb") as f:
        raw_bytes = f.read()
    assert b"sk-proj-supersecretkey12345" not in raw_bytes, "Raw secret must never be plaintext on disk"

    # Rotation and removal
    assert mgr.rotate_credential("openai", "sk-proj-rotatedkey99999") is True
    assert mgr.get_credential("openai") == "sk-proj-rotatedkey99999"
    assert mgr.remove_credential("openai") is True
    assert mgr.get_credential("openai") is None

def test_teacher_escalation_privacy_policies():
    from nexus_ai.agent.teacher_controller import (
        TeacherController, EscalationPolicy, TeacherSelection
    )
    from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse

    class DummyProvider(LLMProvider):
        @property
        def id(self): return "claude"
        @property
        def name(self): return "Claude"
        def supports_tools(self): return True
        async def list_models(self): return []
        async def chat(self, req: ChatRequest): return ChatResponse(content="ok", model="claude-3-5-sonnet")
        async def stream_chat(self, req): yield ""

    tc = TeacherController()
    dummy_teacher = DummyProvider()

    # 1. LOCAL_ONLY policy strictly prohibits escalation even on student failure
    dec_local = tc.evaluate_escalation(
        user_message="Do CAD task",
        student_failed=True,
        is_training_mode=True,
        teacher_provider=dummy_teacher,
        policy=EscalationPolicy.LOCAL_ONLY
    )
    assert dec_local.should_escalate is False
    assert "LOCAL_ONLY" in dec_local.reason

    # 2. ASK_BEFORE_ESCALATION requires consent before sending private data
    dec_consent = tc.evaluate_escalation(
        user_message="Do CAD task",
        student_failed=True,
        is_training_mode=True,
        teacher_provider=dummy_teacher,
        policy=EscalationPolicy.ASK_BEFORE_ESCALATION,
        user_has_consented=False
    )
    assert dec_consent.should_escalate is False
    assert dec_consent.requires_consent is True

    # When user consents, escalation is authorized
    dec_consented = tc.evaluate_escalation(
        user_message="Do CAD task",
        student_failed=True,
        is_training_mode=True,
        teacher_provider=dummy_teacher,
        policy=EscalationPolicy.ASK_BEFORE_ESCALATION,
        user_has_consented=True
    )
    assert dec_consented.should_escalate is True

    # 3. MANUAL_TEACHER blocks automatic escalation unless explicitly prompted
    dec_manual_auto = tc.evaluate_escalation(
        user_message="Solve equation",
        student_failed=True,
        is_training_mode=True,
        teacher_provider=dummy_teacher,
        policy=EscalationPolicy.MANUAL_TEACHER
    )
    assert dec_manual_auto.should_escalate is False

    dec_manual_explicit = tc.evaluate_escalation(
        user_message="@teacher please review this equation",
        student_failed=False,
        is_training_mode=True,
        teacher_provider=dummy_teacher,
        policy=EscalationPolicy.MANUAL_TEACHER
    )
    assert dec_manual_explicit.should_escalate is True

def test_authentication_by_default_enforcement():
    from starlette.testclient import TestClient
    from nexus_ai.main import app
    from nexus_ai.security.auth import auth_manager

    client = TestClient(app)

    # 1. Public endpoints
    assert client.get("/health").status_code == 200

    # 2. Functional endpoints must require auth by default (401)
    assert client.get("/config").status_code == 401
    assert client.post("/chat", json={"message": "hello"}).status_code == 401
    assert client.get("/agent/tasks").status_code == 401
    assert client.get("/forge/stats").status_code == 401

    # 3. Authenticated requests with token succeed
    res = client.get("/config", headers={"X-Nexus-Token": auth_manager.token})
    assert res.status_code == 200

    # 4. Host validation prevents DNS rebinding (403)
    res_host = client.get("/health", headers={"Host": "attacker.com"})
    assert res_host.status_code == 403

    # 5. Origin validation prevents unauthorized web page access (403)
    res_origin = client.get("/health", headers={"Origin": "http://malicious.website.org"})
    assert res_origin.status_code == 403


