import sqlite3
import os
import time
import json
import hashlib
from typing import List, Dict, Any, Optional
from enum import Enum

class MemoryScope(str, Enum):
    CONVERSATION = "CONVERSATION"
    PERSONAL = "PERSONAL"
    PROJECT = "PROJECT"
    PROCEDURAL = "PROCEDURAL"
    EPISODIC = "EPISODIC"
    TRAINING = "TRAINING"

    # Backward compatibility aliases
    WORKING = "CONVERSATION"
    SEMANTIC = "PROJECT"

class MemoryManager:
    """
    Advanced multi-tier memory manager for Nexus AI OS.
    Supports strict scope isolation across:
    - CONVERSATION (recent dialogue, tool results)
    - PERSONAL (user preferences, instructions)
    - PROJECT (architecture decisions, technical constraints)
    - PROCEDURAL (verified skills and reusable workflows)
    - EPISODIC (past task executions and outcomes)
    - TRAINING (privacy-approved learning demonstrations)
    """
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            app_data = os.environ.get("APPDATA") or os.path.expanduser("~")
            base_dir = os.path.join(app_data, "NexusAI", "data")
            os.makedirs(base_dir, exist_ok=True)
            self.db_path = os.path.join(base_dir, "nexus_memory.db")
        else:
            self.db_path = db_path
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope TEXT NOT NULL,
                content TEXT NOT NULL,
                context TEXT,
                source TEXT DEFAULT 'user',
                verified INTEGER DEFAULT 0,
                content_hash TEXT,
                confidence REAL DEFAULT 1.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memory_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fact TEXT NOT NULL,
                context TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS graph_entities (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                attributes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS graph_relationships (
                source_id TEXT,
                target_id TEXT,
                relation TEXT NOT NULL,
                confidence REAL DEFAULT 1.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(source_id) REFERENCES graph_entities(id),
                FOREIGN KEY(target_id) REFERENCES graph_entities(id),
                PRIMARY KEY (source_id, target_id, relation)
            )
        ''')
        
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_scope ON memories(scope)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_hash ON memories(content_hash)")

        cursor.execute("PRAGMA journal_mode = WAL;")
        cursor.execute("PRAGMA synchronous = NORMAL;")
        self._fts_enabled = False
        try:
            cursor.execute('''
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                USING fts5(content, context, content='memories', content_rowid='id')
            ''')
            cursor.execute('''
                INSERT INTO memories_fts(rowid, content, context)
                SELECT id, content, COALESCE(context, '') FROM memories
                WHERE id NOT IN (SELECT rowid FROM memories_fts)
            ''')
            self._fts_enabled = True
        except sqlite3.OperationalError:
            self._fts_enabled = False
        
        conn.commit()
        conn.close()

    def add_fact(self, fact: str, context: str = None) -> int:
        return self.add_memory(content=fact, scope=MemoryScope.PROJECT, context=context)

    def get_relevant_facts(self, query: str = None) -> List[str]:
        mems = self.search_memory(query=query or "", limit=10)
        return [m["content"] for m in mems]

    def add_memory(
        self,
        content: str,
        scope: MemoryScope = MemoryScope.PROJECT,
        context: Optional[str] = None,
        source: str = "user",
        verified: bool = False,
        confidence: float = 1.0
    ) -> int:
        if not content or not content.strip():
            raise ValueError("Memory content cannot be empty.")
            
        clean_content = content.strip()
        scope_str = scope.value if isinstance(scope, MemoryScope) else str(scope).upper()
        content_hash = hashlib.sha256(f"{scope_str}:{clean_content.lower()}".encode("utf-8")).hexdigest()

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Check duplicate
        cursor.execute("SELECT id FROM memories WHERE content_hash = ?", (content_hash,))
        row = cursor.fetchone()
        if row:
            conn.close()
            return row[0]

        cursor.execute(
            """
            INSERT INTO memories (scope, content, context, source, verified, content_hash, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (scope_str, clean_content, context, source, 1 if verified else 0, content_hash, confidence)
        )
        mem_id = cursor.lastrowid
        cursor.execute("INSERT INTO memory_facts (fact, context) VALUES (?, ?)", (clean_content, context))
        if getattr(self, "_fts_enabled", False):
            try:
                cursor.execute(
                    "INSERT INTO memories_fts(rowid, content, context) VALUES (?, ?, ?)",
                    (mem_id, clean_content, context or ""),
                )
            except sqlite3.OperationalError:
                pass
        conn.commit()
        conn.close()
        return mem_id

    def search_memory(
        self,
        query: str,
        scope: Optional[MemoryScope] = None,
        limit: int = 15
    ) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        clean_q = (query or "").strip()
        scope_str = scope.value if isinstance(scope, MemoryScope) else (str(scope).upper() if scope else None)
        results_by_id: Dict[int, Dict[str, Any]] = {}

        # 1. BM25 FTS5 ranked search when query has searchable terms
        if clean_q and getattr(self, "_fts_enabled", False):
            import re
            tokens = re.findall(r"[a-zA-Z0-9_]{2,}", clean_q)
            if tokens:
                fts_expr = " OR ".join(f'"{t}"' for t in tokens[:12])
                try:
                    if scope_str:
                        cursor.execute(
                            """
                            SELECT m.*, bm25(memories_fts) AS rank_score
                            FROM memories_fts f
                            JOIN memories m ON m.id = f.rowid
                            WHERE memories_fts MATCH ? AND m.scope = ?
                            ORDER BY rank_score ASC, m.confidence DESC, m.updated_at DESC
                            LIMIT ?
                            """,
                            (fts_expr, scope_str, limit),
                        )
                    else:
                        cursor.execute(
                            """
                            SELECT m.*, bm25(memories_fts) AS rank_score
                            FROM memories_fts f
                            JOIN memories m ON m.id = f.rowid
                            WHERE memories_fts MATCH ?
                            ORDER BY rank_score ASC, m.confidence DESC, m.updated_at DESC
                            LIMIT ?
                            """,
                            (fts_expr, limit),
                        )
                    for r in cursor.fetchall():
                        d = dict(r)
                        d.pop("rank_score", None)
                        results_by_id[d["id"]] = d
                except sqlite3.OperationalError:
                    pass

        # 2. Substring LIKE fallback to guarantee partial/short-token recall
        if len(results_by_id) < limit:
            query_str = f"%{clean_q.lower()}%" if clean_q else "%"
            if scope_str:
                cursor.execute(
                    """
                    SELECT * FROM memories 
                    WHERE scope = ? AND (LOWER(content) LIKE ? OR LOWER(COALESCE(context, '')) LIKE ?)
                    ORDER BY confidence DESC, updated_at DESC LIMIT ?
                    """,
                    (scope_str, query_str, query_str, limit)
                )
            else:
                cursor.execute(
                    """
                    SELECT * FROM memories 
                    WHERE LOWER(content) LIKE ? OR LOWER(COALESCE(context, '')) LIKE ?
                    ORDER BY confidence DESC, updated_at DESC LIMIT ?
                    """,
                    (query_str, query_str, limit)
                )
            for r in cursor.fetchall():
                d = dict(r)
                if d["id"] not in results_by_id:
                    results_by_id[d["id"]] = d
                    if len(results_by_id) >= limit:
                        break

        conn.close()
        return list(results_by_id.values())[:limit]

    def list_all_memories(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM memories ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        results = [dict(r) for r in rows]
        conn.close()
        return results

    def update_memory(self, memory_id: int, new_content: str, new_context: Optional[str] = None) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE memories
            SET content = ?, context = COALESCE(?, context), updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_content.strip(), new_context, memory_id)
        )
        changed = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return changed

    def delete_memory(self, memory_id: int) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        changed = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return changed

    def export_memories(self, scope: Optional[MemoryScope] = None) -> List[Dict[str, Any]]:
        return self.search_memory(query="", scope=scope, limit=1000)

    async def extract_and_store_graph(self, text: str, llm: Any) -> Dict[str, Any]:
        from nexus_ai.providers.base import ChatMessage, ChatRequest
        prompt = f"Extract knowledge graph entities and relationships from this text as JSON:\n{text}"
        if hasattr(llm, "generate"):
            res = await llm.generate(prompt)
        else:
            resp = await llm.chat(ChatRequest(model="default", messages=[ChatMessage(role="user", content=prompt)]))
            res = resp.content if hasattr(resp, "content") else str(resp)
        
        import json
        clean_res = res.strip()
        if "```json" in clean_res:
            clean_res = clean_res.split("```json")[1].split("```")[0].strip()
        elif "```" in clean_res:
            clean_res = clean_res.split("```")[1].split("```")[0].strip()
            
        data = json.loads(clean_res)
        entities = data.get("entities", [])
        relationships = data.get("relationships", [])

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        for ent in entities:
            ent_id = ent.get("id") or ent.get("name")
            cursor.execute(
                "INSERT OR REPLACE INTO graph_entities (id, name, type) VALUES (?, ?, ?)",
                (ent_id, ent.get("name"), ent.get("type", "General"))
            )
            
        for rel in relationships:
            cursor.execute(
                "INSERT OR REPLACE INTO graph_relationships (source_id, target_id, relation) VALUES (?, ?, ?)",
                (rel.get("source"), rel.get("target"), rel.get("relation"))
            )
            
        conn.commit()
        conn.close()
        return data

    def get_graph(self) -> Dict[str, Any]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM graph_entities")
        nodes = [dict(r) for r in cursor.fetchall()]
        cursor.execute("SELECT * FROM graph_relationships")
        edges = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return {
            "nodes": nodes,
            "edges": edges,
            "entities": nodes,
            "relationships": edges
        }

