import time
import os
import sqlite3
import json
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.intelligence.cost")

class UsageRecord(BaseModel):
    id: Optional[int] = None
    task_id: Optional[str] = None
    model_id: str
    provider_id: str
    is_local: bool
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    saved_cost_usd: float # Amount saved by running on local model instead of cloud
    timestamp: float = Field(default_factory=time.time)

class CostTracker:
    def __init__(self, db_path: Optional[str] = None):
        if not db_path:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.db_path = os.path.join(base_dir, "..", "..", "nexus_ai_usage.db")
        else:
            self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS usage_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT,
                    model_id TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    is_local INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    estimated_cost_usd REAL NOT NULL,
                    saved_cost_usd REAL NOT NULL,
                    timestamp REAL NOT NULL
                )
            """)
            conn.commit()

    def record_usage(
        self,
        model_id: str,
        provider_id: str,
        is_local: bool,
        input_tokens: int,
        output_tokens: int,
        task_id: Optional[str] = None,
        cost_per_1k_input: float = 0.0,
        cost_per_1k_output: float = 0.0
    ) -> UsageRecord:
        # Standard cloud benchmark cost for savings comparison: $0.003/1k in, $0.015/1k out
        benchmark_cost = (input_tokens / 1000.0) * 0.003 + (output_tokens / 1000.0) * 0.015

        if is_local:
            cost = 0.0
            saved = benchmark_cost
        else:
            cost = (input_tokens / 1000.0) * cost_per_1k_input + (output_tokens / 1000.0) * cost_per_1k_output
            saved = 0.0

        record = UsageRecord(
            task_id=task_id,
            model_id=model_id,
            provider_id=provider_id,
            is_local=is_local,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=round(cost, 6),
            saved_cost_usd=round(saved, 6),
            timestamp=time.time()
        )

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO usage_records (
                    task_id, model_id, provider_id, is_local,
                    input_tokens, output_tokens, estimated_cost_usd, saved_cost_usd, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                record.task_id, record.model_id, record.provider_id,
                1 if record.is_local else 0,
                record.input_tokens, record.output_tokens,
                record.estimated_cost_usd, record.saved_cost_usd, record.timestamp
            ))
            conn.commit()
            record.id = cursor.lastrowid

        return record

    def get_summary(self) -> Dict[str, Any]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    COUNT(*) as total_calls,
                    SUM(is_local) as local_calls,
                    SUM(input_tokens) as total_input_tokens,
                    SUM(output_tokens) as total_output_tokens,
                    SUM(estimated_cost_usd) as total_spend_usd,
                    SUM(saved_cost_usd) as total_saved_usd
                FROM usage_records
            """)
            row = cursor.fetchone()
            total_calls = row["total_calls"] or 0
            local_calls = row["local_calls"] or 0
            autonomy_rate = round((local_calls / total_calls * 100.0), 1) if total_calls > 0 else 100.0

            return {
                "total_calls": total_calls,
                "local_calls": local_calls,
                "cloud_calls": total_calls - local_calls,
                "local_autonomy_rate_pct": autonomy_rate,
                "total_input_tokens": row["total_input_tokens"] or 0,
                "total_output_tokens": row["total_output_tokens"] or 0,
                "total_spend_usd": round(row["total_spend_usd"] or 0.0, 4),
                "total_saved_usd": round(row["total_saved_usd"] or 0.0, 4)
            }

# Global singleton
cost_tracker = CostTracker()
