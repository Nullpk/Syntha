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
        # Redact any strings in details
        clean_details = {}
        for k, v in details.items():
            if isinstance(v, str):
                clean_details[k] = self.redact(v)
            elif isinstance(v, list):
                clean_details[k] = [self.redact(item) if isinstance(item, str) else item for item in v]
            else:
                clean_details[k] = v

        record = {
            "timestamp": datetime.utcnow().isoformat(),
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
