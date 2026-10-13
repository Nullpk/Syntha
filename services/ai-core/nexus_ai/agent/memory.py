import sqlite3
import os
import time
import json
import hashlib
from typing import List, Dict, Any, Optional
from enum import Enum

class MemoryScope(str, Enum):
    WORKING = "WORKING"
    EPISODIC = "EPISODIC"
    SEMANTIC = "SEMANTIC"
    PROCEDURAL = "PROCEDURAL"

class MemoryManager:
    """
    Advanced multi-tier memory manager for Nexus AI OS.
    Supports Working, Episodic, Semantic, and Procedural memory,
    plus an integrated entity-relationship knowledge graph with full CRUD,
    search, and provenance tracking.
    """
    def __init__(self, db_path: str = "./nexus_ai_memory.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Multi-scope memory entries table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope TEXT NOT NULL,
                content TEXT NOT NULL,
                context TEXT,
                source TEXT DEFAULT 'user',
                confidence REAL DEFAULT 1.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Backward-compatibility view or table for memory_facts
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memory_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fact TEXT NOT NULL,
                context TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Graph nodes (entities)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS graph_entities (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                attributes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Graph edges (relationships)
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
        
        conn.commit()
        conn.close()

    # Legacy compatibility methods
    def add_fact(self, fact: str, context: str = None) -> int:
        return self.add_memory(content=fact, scope=MemoryScope.SEMANTIC, context=context)

    def get_relevant_facts(self, query: str = None) -> List[str]:
        mems = self.search_memory(query=query or "", limit=10)
        return [m["content"] for m in mems]

    # Enhanced CRUD methods
    def add_memory(
        self,
        content: str,
        scope: MemoryScope = MemoryScope.SEMANTIC,
        context: Optional[str] = None,
        source: str = "user",
        confidence: float = 1.0
    ) -> int:
        if not content or not content.strip():
            raise ValueError("Memory content cannot be empty.")
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Insert into main memories table
        cursor.execute(
            """
            INSERT INTO memories (scope, content, context, source, confidence)
            VALUES (?, ?, ?, ?, ?)
            """,
            (scope.value if isinstance(scope, MemoryScope) else str(scope), content.strip(), context, source, confidence)
        )
        mem_id = cursor.lastrowid
        
        # Mirror to memory_facts for legacy readers
        cursor.execute("INSERT INTO memory_facts (fact, context) VALUES (?, ?)", (content.strip(), context))
        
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
        
        query_str = f"%{query.strip().lower()}%" if query else "%"
        
        if scope:
            cursor.execute(
                """
                SELECT * FROM memories 
                WHERE scope = ? AND (LOWER(content) LIKE ? OR LOWER(COALESCE(context, '')) LIKE ?)
                ORDER BY updated_at DESC LIMIT ?
                """,
                (scope.value if isinstance(scope, MemoryScope) else str(scope), query_str, query_str, limit)
            )
        else:
            cursor.execute(
                """
                SELECT * FROM memories 
                WHERE LOWER(content) LIKE ? OR LOWER(COALESCE(context, '')) LIKE ?
                ORDER BY updated_at DESC LIMIT ?
                """,
                (query_str, query_str, limit)
            )
            
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows

    def update_memory(self, memory_id: int, content: str, context: Optional[str] = None) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE memories 
            SET content = ?, context = COALESCE(?, context), updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (content.strip(), context, memory_id)
        )
        updated = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return updated

    def delete_memory(self, memory_id: int) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        deleted = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return deleted

    def list_all_memories(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM memories ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows

    # Knowledge Graph management
    def get_graph(self) -> Dict[str, Any]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM graph_entities ORDER BY name ASC")
        entities = [dict(r) for r in cursor.fetchall()]
        
        cursor.execute(
            """
            SELECT r.source_id, e1.name as source_name, r.target_id, e2.name as target_name, r.relation, r.confidence
            FROM graph_relationships r
            JOIN graph_entities e1 ON r.source_id = e1.id
            JOIN graph_entities e2 ON r.target_id = e2.id
            """
        )
        relationships = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return {
            "entities": entities,
            "relationships": relationships
        }

    async def extract_and_store_graph(self, chat_history: str, provider: Any):
        """
        Uses an LLM provider to extract knowledge graph entities and relations.
        """
        prompt = f"""
Extract a structured knowledge graph from the following conversation.
Return ONLY valid JSON with this exact schema:
{{
  "entities": [ {{"name": "...", "type": "Person|Project|Tool|Concept"}} ],
  "relationships": [ {{"source": "entity_name", "target": "entity_name", "relation": "WORKS_ON|PREFERS|USES"}} ]
}}
Conversation:
{chat_history}
"""
        try:
            response = await provider.generate(prompt) if hasattr(provider, 'generate') else await provider.chat([{"role": "user", "content": prompt}])
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            if start_idx == -1 or end_idx == 0:
                return
                
            json_str = response[start_idx:end_idx]
            data = json.loads(json_str)
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            entity_id_map = {}
            for ent in data.get('entities', []):
                name = ent.get('name', '').strip()
                etype = ent.get('type', 'Concept')
                if name:
                    eid = hashlib.md5(name.lower().encode()).hexdigest()
                    entity_id_map[name.lower()] = eid
                    cursor.execute(
                        "INSERT OR REPLACE INTO graph_entities (id, name, type) VALUES (?, ?, ?)",
                        (eid, name, etype)
                    )
                    
            for rel in data.get('relationships', []):
                source = rel.get('source', '').strip().lower()
                target = rel.get('target', '').strip().lower()
                relation = rel.get('relation', '').strip()
                
                s_id = entity_id_map.get(source)
                t_id = entity_id_map.get(target)
                
                if s_id and t_id and relation:
                    cursor.execute(
                        "INSERT OR REPLACE INTO graph_relationships (source_id, target_id, relation) VALUES (?, ?, ?)",
                        (s_id, t_id, relation)
                    )
                    
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Graph extraction failed: {e}")
