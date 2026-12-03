"""Device-scoped SQLite records. Vectors are JSON, never untrusted pickle/index files."""

import sqlite3
from pathlib import Path


class LibraryStore:
    def __init__(self, path: Path | str = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=3000")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS library_meta(version INTEGER NOT NULL);
        INSERT INTO library_meta SELECT 1 WHERE NOT EXISTS(SELECT 1 FROM library_meta);
        CREATE TABLE IF NOT EXISTS sessions(
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, started REAL NOT NULL,
          updated REAL NOT NULL, summary TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS turns(
          id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
          owner TEXT NOT NULL, user TEXT NOT NULL, assistant TEXT NOT NULL, created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS turns_owner_time ON turns(owner,created DESC);
        CREATE TABLE IF NOT EXISTS memories(
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL,
          key TEXT NOT NULL, content TEXT NOT NULL, normalized TEXT NOT NULL,
          status TEXT NOT NULL, importance REAL NOT NULL, created REAL NOT NULL,
          updated REAL NOT NULL,
          revision INTEGER NOT NULL, source_turn TEXT REFERENCES turns(id) ON DELETE SET NULL,
          source_session TEXT,
          vector TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS memories_owner_status ON memories(owner,status,updated DESC);
        CREATE TABLE IF NOT EXISTS documents(
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, digest TEXT NOT NULL,
          version INTEGER NOT NULL, allow_external INTEGER NOT NULL, created REAL NOT NULL,
          raw BLOB NOT NULL, model_id TEXT NOT NULL DEFAULT 'local-hash-64-v1',
          category TEXT NOT NULL DEFAULT 'general');
        CREATE UNIQUE INDEX IF NOT EXISTS document_owner_name ON documents(owner,name);
        CREATE TABLE IF NOT EXISTS chunks(
          id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          owner TEXT NOT NULL, version INTEGER NOT NULL, position INTEGER NOT NULL,
          location TEXT NOT NULL, text TEXT NOT NULL, vector TEXT NOT NULL,
          remote_vector TEXT, remote_model TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
          chunk_id UNINDEXED, owner UNINDEXED, tokens);
        CREATE TRIGGER IF NOT EXISTS chunks_delete AFTER DELETE ON chunks BEGIN
          DELETE FROM chunks_fts WHERE chunk_id=old.id;
        END;
        CREATE TABLE IF NOT EXISTS reminders(
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
          due REAL NOT NULL, status TEXT NOT NULL, created REAL NOT NULL);
        """)
        if self.db.execute("SELECT version FROM library_meta").fetchone()[0] != 1:
            self.db.close()
            raise ValueError("Unsupported library schema; original data preserved")
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(documents)")}
        if "category" not in columns:
            self.db.execute(
                "ALTER TABLE documents ADD COLUMN category TEXT NOT NULL DEFAULT 'general'"
            )
            self.db.commit()

    def rows(self, sql: str, params=()) -> list[dict]:
        return [dict(row) for row in self.db.execute(sql, params)]

    def one(self, sql: str, params=()) -> dict:
        row = self.db.execute(sql, params).fetchone()
        if row is None:
            raise ValueError("Record not found in this device")
        return dict(row)

    def close(self):
        self.db.close()
