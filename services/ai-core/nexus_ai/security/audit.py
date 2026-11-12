import json
import os
import re
from datetime import datetime
from typing import Dict, Any, Optional

class AuditLogger:
    """
    Structured security audit logger with automatic secret redaction.
    """
    def __init__(self, log_dir: Optional[str] = None):
        if log_dir is None:
            self.log_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "logs"))
        else:
            self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)
        self.audit_file = os.path.join(self.log_dir, "security_audit.jsonl")
        
        # Redaction patterns for secrets (API keys, tokens, passwords)
        self.redact_patterns = [
            (re.compile(r"sk-[a-zA-Z0-9_\-]{20,}", re.IGNORECASE), "sk-***REDACTED***"),
            (re.compile(r"sk-ant-[a-zA-Z0-9_\-]{20,}", re.IGNORECASE), "sk-ant-***REDACTED***"),
            (re.compile(r"ghp_[a-zA-Z0-9]{20,}"), "ghp_***REDACTED***"),
            (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "AIza***REDACTED***"),
            (re.compile(r"AKIA[0-9A-Z]{16}"), "AKIA***REDACTED***"),
            (re.compile(r"bearer\s+[a-zA-Z0-9_\-\.]{20,}", re.IGNORECASE), "Bearer ***REDACTED***"),
            (re.compile(r"(password|secret|token|api_key)=([^\s&]+)", re.IGNORECASE), r"\1=***REDACTED***"),
        ]

    def redact(self, text: str) -> str:
        if not text or not isinstance(text, str):
            return text
        sanitized = text
        for pattern, replacement in self.redact_patterns:
            sanitized = pattern.sub(replacement, sanitized)
        return sanitized

    def _redact_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, list):
            return [self._redact_value(item) for item in value]
        if isinstance(value, dict):
            return {k: self._redact_value(v) for k, v in value.items()}
        return value

    def log_event(
        self,
        event_type: str,
        tool_name: str,
        tier: str,
        status: str,
        details: Dict[str, Any],
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Records an immutable audit event to security_audit.jsonl
        """
        from datetime import timezone
        clean_details = self._redact_value(details)

        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "tool_name": tool_name,
            "tier": tier,
            "status": status,
            "session_id": session_id or "default",
            "details": clean_details
        }

        try:
            with open(self.audit_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception as e:
            pass

        return record

    def log_action(self, action: str, details: Optional[Dict[str, Any]] = None, status: str = "success", tier: str = "read_only", session_id: str = "default"):
        return self.log_event(
            event_type="action",
            tool_name=action,
            tier=tier,
            status=status,
            details=details or {},
            session_id=session_id
        )

audit_logger = AuditLogger()
