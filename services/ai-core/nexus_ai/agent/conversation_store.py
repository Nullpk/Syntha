import os
import json
import time
import sqlite3
from typing import List, Dict, Any, Optional

class ConversationStore:
    """
    Embedded SQLite Store for Nexus AI Conversations and Messages.
    Persists multi-session chat histories across reboots and local OS sessions.
    """
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            self.db_path = os.path.join(base_dir, "nexus_ai_conversations.db")
        else:
            self.db_path = db_path

        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    model TEXT
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    model TEXT,
                    timestamp REAL NOT NULL,
                    tools_used TEXT,
                    FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
                );
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
            """)
            conn.commit()

    def list_conversations(self) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT 
                    c.id, 
                    c.title, 
                    c.created_at, 
                    c.updated_at, 
                    c.model,
                    COUNT(m.id) as message_count
                FROM conversations c
                LEFT JOIN messages m ON c.id = m.conversation_id
                GROUP BY c.id
                ORDER BY c.updated_at DESC;
            """).fetchall()

            return [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "createdAt": int(r["created_at"] * 1000),
                    "updatedAt": int(r["updated_at"] * 1000),
                    "model": r["model"],
                    "messageCount": r["message_count"]
                }
                for r in rows
            ]

    def get_conversation(self, conv_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            conv_row = conn.execute(
                "SELECT id, title, created_at, updated_at, model FROM conversations WHERE id = ?",
                (conv_id,)
            ).fetchone()

            if not conv_row:
                return None

            msg_rows = conn.execute(
                "SELECT id, role, content, model, timestamp, tools_used FROM messages WHERE conversation_id = ? ORDER BY timestamp ASC",
                (conv_id,)
            ).fetchall()

            messages = []
            for m in msg_rows:
                tools_used = None
                if m["tools_used"]:
                    try:
                        tools_used = json.loads(m["tools_used"])
                    except Exception:
                        pass
                messages.append({
                    "id": m["id"],
                    "role": m["role"],
                    "content": m["content"],
                    "model": m["model"],
                    "timestamp": int(m["timestamp"] * 1000),
                    "toolsUsed": tools_used
                })

            return {
                "id": conv_row["id"],
                "title": conv_row["title"],
                "createdAt": int(conv_row["created_at"] * 1000),
                "updatedAt": int(conv_row["updated_at"] * 1000),
                "model": conv_row["model"],
                "messages": messages
            }

    def create_conversation(
        self, 
        conv_id: str, 
        title: str = "New Conversation", 
        model: str = "nullpk-3b.gguf", 
        initial_messages: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        now = time.time()
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO conversations (id, title, created_at, updated_at, model) VALUES (?, ?, ?, ?, ?)",
                (conv_id, title, now, now, model)
            )

            if initial_messages:
                import uuid
                for idx, msg in enumerate(initial_messages):
                    m_id = msg.get("id") or f"msg-{int(now*1000)}-{idx}-{uuid.uuid4().hex[:6]}"
                    m_role = msg.get("role", "assistant")
                    m_content = msg.get("content", "")
                    m_model = msg.get("model", model)
                    m_ts = (msg.get("timestamp") or (now * 1000)) / 1000.0
                    m_tools = json.dumps(msg.get("toolsUsed", [])) if msg.get("toolsUsed") else None

                    conn.execute("""
                        INSERT OR REPLACE INTO messages (id, conversation_id, role, content, model, timestamp, tools_used)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (m_id, conv_id, m_role, m_content, m_model, m_ts, m_tools))

            conn.commit()

        return self.get_conversation(conv_id)

    def append_message(self, conv_id: str, message: Dict[str, Any]) -> None:
        import uuid
        now = time.time()
        m_id = message.get("id") or f"msg-{int(now * 1000)}-{uuid.uuid4().hex[:6]}"
        m_role = message.get("role", "user")
        m_content = message.get("content", "")
        m_model = message.get("model")
        m_ts = (message.get("timestamp") or (now * 1000)) / 1000.0
        m_tools = json.dumps(message.get("toolsUsed", [])) if message.get("toolsUsed") else None

        with self._get_connection() as conn:
            # Ensure conversation exists
            conn.execute("""
                INSERT OR IGNORE INTO conversations (id, title, created_at, updated_at, model)
                VALUES (?, ?, ?, ?, ?)
            """, (conv_id, "New Conversation", now, now, m_model or "nullpk-3b.gguf"))

            conn.execute("""
                INSERT OR REPLACE INTO messages (id, conversation_id, role, content, model, timestamp, tools_used)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (m_id, conv_id, m_role, m_content, m_model, m_ts, m_tools))

            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conv_id)
            )
            conn.commit()

    def update_title(self, conv_id: str, title: str) -> bool:
        now = time.time()
        with self._get_connection() as conn:
            cursor = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, conv_id)
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_conversation(self, conv_id: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            conn.commit()
            return cursor.rowcount > 0

    def clear_messages(self, conv_id: str) -> bool:
        with self._get_connection() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (time.time(), conv_id))
            conn.commit()
            return True

conversation_store = ConversationStore()
