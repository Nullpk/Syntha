"""
Nexus AI - Observability, System Diagnostics & Support Bundle Generator
Provides system health monitoring, diagnostic metrics, and sanitized diagnostic bundles.
Redacts credentials, secrets, and private payload content by default.
"""

import os
import sys
import time
import re
import sqlite3
import platform
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.intelligence.diagnostics")

SECRET_PATTERNS = [
    re.compile(r"sk-[a-zA-Z0-9_-]{20,}", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z-_]{35}", re.IGNORECASE),
    re.compile(r"nexus_sec_[a-zA-Z0-9_-]{16,}", re.IGNORECASE),
    re.compile(r"(?i)(password|secret|api_key|token)[\"']?\s*[:=]\s*[\"']?([^\"'\s]+)", re.IGNORECASE)
]

def redact_secrets(text: str) -> str:
    """Sanitize strings by redacting known API keys and secrets."""
    if not isinstance(text, str):
        return text
    sanitized = text
    for pattern in SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED_SECRET]", sanitized)
    return sanitized

class SystemHealthReport(BaseModel):
    timestamp: float = Field(default_factory=time.time)
    platform: str
    python_version: str
    backend_status: str = "HEALTHY"
    uptime_seconds: float
    cpu_cores: int
    ram_total_gb: float
    ram_available_gb: float
    gpu_available: bool
    gpu_name: Optional[str] = None
    vram_total_gb: float = 0.0
    vram_available_gb: float = 0.0
    database_integrity: Dict[str, str] = Field(default_factory=dict)
    mcp_servers: Dict[str, str] = Field(default_factory=dict)
    active_tasks: int = 0
    training_status: str = "IDLE"

class DiagnosticsCollector:
    def __init__(self):
        self.start_time = time.time()
        self.recent_errors: List[Dict[str, Any]] = []

    def record_error(self, source: str, message: str, details: Optional[Dict[str, Any]] = None):
        sanitized_msg = redact_secrets(message)
        self.recent_errors.append({
            "timestamp": time.time(),
            "source": source,
            "message": sanitized_msg,
            "details": {k: redact_secrets(str(v)) for k, v in (details or {}).items()}
        })
        if len(self.recent_errors) > 50:
            self.recent_errors.pop(0)

    def check_database_integrity(self) -> Dict[str, str]:
        results = {}
        db_paths = [
            os.path.join(os.path.expanduser("~"), ".nexus", "nexus_user_vault.db"),
            os.path.join(os.path.expanduser("~"), ".nexus", "forge_training.db"),
            os.path.join(os.path.expanduser("~"), ".nexus", "nexus_conversations.db")
        ]
        for p in db_paths:
            name = os.path.basename(p)
            if os.path.exists(p):
                try:
                    conn = sqlite3.connect(p)
                    cursor = conn.cursor()
                    cursor.execute("PRAGMA integrity_check;")
                    row = cursor.fetchone()
                    results[name] = row[0] if row else "unknown"
                    conn.close()
                except Exception as e:
                    results[name] = f"error: {str(e)}"
            else:
                results[name] = "not_yet_created"
        return results

    def get_system_health(self, mcp_manager: Any = None, task_orchestrator: Any = None, training_trainer: Any = None) -> SystemHealthReport:
        from nexus_ai.intelligence.capability_registry import capability_registry
        hw = capability_registry.hardware

        mcp_status = {}
        if mcp_manager:
            servers = mcp_manager.get_servers_status() if hasattr(mcp_manager, "get_servers_status") else []
            for s in servers:
                if isinstance(s, dict):
                    sid = s.get("server_id") or s.get("id") or "unknown"
                    mcp_status[sid] = s.get("status", "unknown")
                else:
                    mcp_status[s.server_id] = s.status.value if hasattr(s.status, "value") else str(s.status)

        active_tasks_count = 0
        if task_orchestrator:
            try:
                tasks = task_orchestrator.list_tasks()
                active_tasks_count = len([t for t in tasks if getattr(t, "status", None) == "RUNNING"])
            except Exception:
                pass

        training_status = "IDLE"
        if training_trainer:
            try:
                active_job = training_trainer.get_active_job()
                if active_job:
                    training_status = active_job.status.value if hasattr(active_job.status, "value") else str(active_job.status)
            except Exception:
                pass

        return SystemHealthReport(
            platform=f"{platform.system()} {platform.release()}",
            python_version=platform.python_version(),
            uptime_seconds=round(time.time() - self.start_time, 2),
            cpu_cores=hw.cpu_cores,
            ram_total_gb=hw.ram_total_gb,
            ram_available_gb=hw.ram_available_gb,
            gpu_available=hw.has_gpu,
            gpu_name=hw.gpu_name,
            vram_total_gb=hw.vram_total_gb,
            vram_available_gb=hw.vram_available_gb,
            database_integrity=self.check_database_integrity(),
            mcp_servers=mcp_status,
            active_tasks=active_tasks_count,
            training_status=training_status
        )

    def generate_support_bundle(self, mcp_manager: Any = None, task_orchestrator: Any = None, training_trainer: Any = None) -> Dict[str, Any]:
        """Generate sanitized support bundle for troubleshooting and diagnostics."""
        health = self.get_system_health(mcp_manager, task_orchestrator, training_trainer)
        return {
            "health": health.dict(),
            "recent_errors": self.recent_errors,
            "version": {
                "nexus_version": "0.2.0-production-hardened",
                "python": sys.version,
                "platform": platform.platform()
            },
            "environment_sanitized": {
                "OS": platform.system(),
                "ARCH": platform.machine(),
                "PROCESSOR": platform.processor()
            }
        }

diagnostics_collector = DiagnosticsCollector()
