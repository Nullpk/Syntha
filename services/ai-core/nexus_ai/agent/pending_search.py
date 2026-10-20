"""Conversation-scoped pending requests; no credentials or tool permissions stored."""
import json
import sqlite3
import time
from pathlib import Path


class PendingSearchStore:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS pending_search (session TEXT PRIMARY KEY, payload TEXT NOT NULL, updated REAL NOT NULL)')

    def get(self, session, workspace):
        if not session or session == 'default':
            return None
        with sqlite3.connect(self.path) as conn:
            row = conn.execute('SELECT payload, updated FROM pending_search WHERE session=?', (session,)).fetchone()
        if not row:
            return None
        payload = json.loads(row[0])
        if time.time() - row[1] > 7 * 86400 or payload['workspace'] != self._workspace(workspace):
            self.clear(session)
            return None
        return payload

    @staticmethod
    def _workspace(workspace):
        return str(Path(workspace).resolve()).casefold() if workspace else None

    def save(self, session, workspace, messages):
        if not session or session == 'default':
            return
        # Bound saved context. Fail explicitly rather than silently forgetting
        # the original objective on a long clarification chain.
        if len(messages) > 30 or sum(len(m['content']) for m in messages) > 24000:
            raise ValueError('Pending request is too long; start a new request.')
        payload = {'workspace':self._workspace(workspace), 'messages':messages}
        with sqlite3.connect(self.path) as conn:
            conn.execute('INSERT OR REPLACE INTO pending_search VALUES (?,?,?)',
                         (session,json.dumps(payload),time.time()))

    def clear(self, session):
        with sqlite3.connect(self.path) as conn:
            conn.execute('DELETE FROM pending_search WHERE session=?', (session,))
