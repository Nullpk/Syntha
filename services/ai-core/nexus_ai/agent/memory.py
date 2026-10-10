import sqlite3
import os
from typing import List, Dict, Any

class MemoryManager:
    def __init__(self, db_path: str = "./nexus_ai_memory.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Flat facts table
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
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Graph edges (relationships)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS graph_relationships (
                source_id TEXT,
                target_id TEXT,
                relation TEXT NOT NULL,
                FOREIGN KEY(source_id) REFERENCES graph_entities(id),
                FOREIGN KEY(target_id) REFERENCES graph_entities(id),
                PRIMARY KEY (source_id, target_id, relation)
            )
        ''')
        
        conn.commit()
        conn.close()

    def add_fact(self, fact: str, context: str = None):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO memory_facts (fact, context) VALUES (?, ?)", (fact, context))
        conn.commit()
        conn.close()

    def get_relevant_facts(self, query: str = None) -> List[str]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT fact FROM memory_facts ORDER BY created_at DESC LIMIT 10")
        facts = [row[0] for row in cursor.fetchall()]
        conn.close()
        return facts

    async def extract_and_store_graph(self, chat_history: str, provider: Any):
        """
        Uses the provided LLM to extract knowledge graph entities and relations from chat history.
        """
        import json
        import hashlib
        
        prompt = f"""
Extract a knowledge graph from the following conversation.
Return ONLY valid JSON with this exact schema:
{{
  "entities": [ {{"name": "...", "type": "Person|Project|Tool|Concept"}} ],
  "relationships": [ {{"source": "entity_name", "target": "entity_name", "relation": "WORKS_ON|PREFERS|USES"}} ]
}}
Conversation:
{chat_history}
"""
        try:
            # Assuming provider has an async generate() or chat() method
            response = await provider.generate(prompt)
            # Naive json parsing (assuming LLM returns pure JSON)
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            if start_idx == -1 or end_idx == 0:
                return
                
            json_str = response[start_idx:end_idx]
            data = json.loads(json_str)
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Store entities
            entity_id_map = {}
            for ent in data.get('entities', []):
                name = ent.get('name', '').strip()
                etype = ent.get('type', 'Concept')
                if name:
                    eid = hashlib.md5(name.lower().encode()).hexdigest()
                    entity_id_map[name.lower()] = eid
                    cursor.execute("INSERT OR IGNORE INTO graph_entities (id, name, type) VALUES (?, ?, ?)", (eid, name, etype))
                    
            # Store relationships
            for rel in data.get('relationships', []):
                source = rel.get('source', '').strip().lower()
                target = rel.get('target', '').strip().lower()
                relation = rel.get('relation', '').strip()
                
                s_id = entity_id_map.get(source)
                t_id = entity_id_map.get(target)
                
                if s_id and t_id and relation:
                    cursor.execute("INSERT OR IGNORE INTO graph_relationships (source_id, target_id, relation) VALUES (?, ?, ?)", (s_id, t_id, relation))
                    
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Graph extraction failed: {e}")
