"""Extractive, reviewable memory. Only explicit user statements become candidates."""

import json
import math
import re
import time
import unicodedata
from uuid import uuid4

from app.rag.index import checked_matrix, local_vector, tokens, vector_search
from app.storage.library import LibraryStore


def normalize(text: str) -> str:
    return (
        re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text))
        .strip()
        .casefold()
        .rstrip("。.!！?？")
    )


class MemoryEngine:
    def __init__(self, store: LibraryStore, owner: str, max_turns=500):
        self.store, self.owner, self.max_turns = store, owner, max_turns

    def list(self, status="all", offset=0):
        where, params = "owner=?", [self.owner]
        if status != "all":
            where += " AND status=?"
            params.append(status)
        rows = self.store.rows(
            f"SELECT * FROM memories WHERE {where} ORDER BY updated DESC,id LIMIT 20 OFFSET ?",
            (*params, offset),
        )
        for row in rows:
            row.pop("vector")
            row.pop("normalized")
        return rows

    def add(self, kind: str, key: str, content: str, importance=0.6, source_turn=None):
        key, content = key.strip(), content.strip()
        if (
            kind not in {"semantic", "event"}
            or not key
            or not content
            or len(key) > 80
            or len(content) > 500
        ):
            raise ValueError("Invalid memory")
        if not math.isfinite(importance) or not 0 <= importance <= 1:
            raise ValueError("Invalid importance")
        checked_matrix([local_vector(content)])
        source_session = None
        if source_turn:
            source_session = self.store.one(
                "SELECT session_id FROM turns WHERE owner=? AND id=?", (self.owner, source_turn)
            )["session_id"]
        normalized = normalize(content)
        duplicate = self.store.rows(
            "SELECT id FROM memories WHERE owner=? AND key=? AND normalized=? "
            "AND status IN ('candidate','conflict','confirmed')",
            (self.owner, key, normalized),
        )
        if duplicate:
            return duplicate[0]["id"]
        if (
            self.store.db.execute(
                "SELECT count(*) FROM memories WHERE owner=?", (self.owner,)
            ).fetchone()[0]
            >= 2000
        ):
            raise ValueError("Memory limit reached; remove unused records first")
        conflicts = (
            self.store.rows(
                "SELECT id FROM memories WHERE owner=? AND key=? AND kind=? AND status='confirmed'",
                (self.owner, key, kind),
            )
            if kind == "semantic"
            else []
        )
        identity, now = str(uuid4()), time.time()
        with self.store.db:
            self.store.db.execute(
                "INSERT INTO memories VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    identity,
                    self.owner,
                    kind,
                    key,
                    content,
                    normalized,
                    "conflict" if conflicts else "candidate",
                    importance,
                    now,
                    now,
                    1,
                    source_turn,
                    source_session,
                    json.dumps(local_vector(content)),
                ),
            )
        return identity

    def decide(self, identity: str, revision: int, confirm: bool):
        row = self.store.one(
            "SELECT * FROM memories WHERE owner=? AND id=?", (self.owner, identity)
        )
        if row["revision"] != revision or row["status"] not in {"candidate", "conflict"}:
            raise ValueError("Memory changed; refresh before deciding")
        if confirm:
            checked_matrix([json.loads(row["vector"])])
        with self.store.db:
            if confirm and row["kind"] == "semantic":
                self.store.db.execute(
                    "UPDATE memories SET status='superseded',revision=revision+1,updated=? "
                    "WHERE owner=? AND key=? AND kind='semantic' AND status='confirmed'",
                    (time.time(), self.owner, row["key"]),
                )
            self.store.db.execute(
                "UPDATE memories SET status=?,revision=revision+1,updated=? WHERE id=?",
                ("confirmed" if confirm else "rejected", time.time(), identity),
            )

    def edit(self, identity: str, revision: int, content: str):
        row = self.store.one(
            "SELECT * FROM memories WHERE owner=? AND id=?", (self.owner, identity)
        )
        if row["revision"] != revision or not content.strip() or len(content) > 500:
            raise ValueError("Invalid edit or stale revision")
        checked_matrix([local_vector(content)])
        conflicts = (
            self.store.rows(
                "SELECT id FROM memories WHERE owner=? AND key=? AND kind='semantic' "
                "AND status='confirmed' AND id<>? AND normalized<>?",
                (self.owner, row["key"], identity, normalize(content)),
            )
            if row["kind"] == "semantic"
            else []
        )
        # Editing returns to review so a changed assertion is never silently trusted.
        with self.store.db:
            self.store.db.execute(
                "UPDATE memories SET content=?,normalized=?,vector=?,status=?,"
                "revision=revision+1,updated=? WHERE id=?",
                (
                    content.strip(),
                    normalize(content),
                    json.dumps(local_vector(content)),
                    "conflict" if conflicts else "candidate",
                    time.time(),
                    identity,
                ),
            )

    def delete(self, identity: str, revision: int):
        with self.store.db:
            cursor = self.store.db.execute(
                "DELETE FROM memories WHERE owner=? AND id=? AND revision=?",
                (self.owner, identity, revision),
            )
            if not cursor.rowcount:
                raise ValueError("Memory changed or unavailable")

    def search(self, query: str, since=None, until=None, budget=1800):
        params = [self.owner]
        where = "owner=? AND status='confirmed'"
        if since is not None:
            where += " AND created>=?"
            params.append(since)
        if until is not None:
            where += " AND created<=?"
            params.append(until)
        rows = self.store.rows(f"SELECT * FROM memories WHERE {where}", params)
        rows = [row for row in rows if any(json.loads(row["vector"]))]
        if not tokens(query):
            return []
        ranked = vector_search(rows, local_vector(query), limit=min(len(rows), 100))
        terms, now, hits = set(tokens(query)), time.time(), []
        for row, similarity in ranked:
            overlap = terms & set(tokens(row["content"] + row["key"]))
            # Hash fixture vectors alone must not be mistaken for semantic evidence.
            if not overlap:
                continue
            score = (
                0.55 * max(0, similarity)
                + 0.25 * math.exp(-max(0, now - row["created"]) / 2592000)
                + 0.2 * row["importance"]
            )
            hits.append(
                {k: row[k] for k in ("id", "kind", "key", "content", "created", "source_turn")}
                | {"score": score}
            )
        hits.sort(key=lambda row: (-row["score"], row["id"]))
        result, used = [], 0
        for row in hits[:5]:
            cost = len(row["content"]) + len(row["key"]) + 80
            if used + cost > budget:
                break
            result.append(row)
            used += cost
        return result

    def commit(self, session_id: str, turn_id: str, user: str, assistant: str):
        if not session_id or not user or len(user) > 4000 or len(assistant) > 4000:
            raise ValueError("Invalid completed turn")
        existing = self.store.rows("SELECT * FROM turns WHERE id=?", (turn_id,))
        if existing:
            row = existing[0]
            if (
                row["owner"] == self.owner
                and row["session_id"] == session_id
                and row["user"] == user
                and row["assistant"] == assistant
            ):
                return
            raise ValueError("Turn identity is already in use")
        session = self.store.rows("SELECT owner FROM sessions WHERE id=?", (session_id,))
        if session and session[0]["owner"] != self.owner:
            raise ValueError("Session belongs to another device")
        candidate = None
        for pattern, key in (
            (r"^我叫(.{1,40})[。！!]?$", "称呼"),
            (r"^我的专业是(.{1,80})[。！!]?$", "专业"),
        ):
            if re.fullmatch(pattern, user.strip()):
                candidate = ("semantic", key, user.strip()[:500], 0.7)
                break
        preference = re.fullmatch(r"^我(?:不)?喜欢(.{1,120})[。！!]?$", user.strip())
        if preference:
            candidate = (
                "semantic",
                "喜好：" + normalize(preference[1])[:60],
                user.strip()[:500],
                0.7,
            )
        if user.startswith(("记住这件事：", "记住这件事:")) and user[6:].strip():
            candidate = ("event", "用户记录的事件", user[6:][:500], 0.8)
        if re.search(r"[?？]|(?:吗|么|呢)[。.!！]*$", user.strip()):
            candidate = None
        now = time.time()
        with self.store.db:
            self.store.db.execute(
                "INSERT INTO sessions(id,owner,started,updated) VALUES (?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET updated=excluded.updated",
                (session_id, self.owner, now, now),
            )
            self.store.db.execute(
                "INSERT INTO turns VALUES (?,?,?,?,?,?)",
                (turn_id, session_id, self.owner, user, assistant, now),
            )
            self.store.db.execute(
                "DELETE FROM turns WHERE owner=? AND id NOT IN "
                "(SELECT id FROM turns WHERE owner=? ORDER BY created DESC,id LIMIT ?)",
                (self.owner, self.owner, self.max_turns),
            )
            self._summaries()
            if candidate:
                self.add(*candidate, source_turn=turn_id)

    def _summaries(self):
        sessions = self.store.rows("SELECT id FROM sessions WHERE owner=?", (self.owner,))
        for session in sessions:
            recent = self.store.rows(
                "SELECT user FROM turns WHERE session_id=? ORDER BY created DESC,id LIMIT 3",
                (session["id"],),
            )
            summary = (
                "最近用户原话摘录：" + " / ".join(row["user"][:160] for row in reversed(recent))
                if recent
                else ""
            )
            self.store.db.execute(
                "UPDATE sessions SET summary=? WHERE id=?", (summary, session["id"])
            )
        self.store.db.execute(
            "DELETE FROM sessions WHERE owner=? AND NOT EXISTS "
            "(SELECT 1 FROM turns WHERE turns.session_id=sessions.id)",
            (self.owner,),
        )

    def history(self, offset=0):
        return self.store.rows(
            "SELECT id,started,updated,summary,(SELECT count(*) FROM turns "
            "WHERE turns.session_id=sessions.id) AS turn_count FROM sessions WHERE owner=? "
            "ORDER BY updated DESC,id LIMIT 10 OFFSET ?",
            (self.owner, offset),
        )

    def session_turns(self, session_id: str, offset=0):
        self.store.one("SELECT id FROM sessions WHERE owner=? AND id=?", (self.owner, session_id))
        return self.store.rows(
            "SELECT id,user,assistant,created FROM turns "
            "WHERE owner=? AND session_id=? "
            "ORDER BY created,id LIMIT 5 OFFSET ?",
            (self.owner, session_id, offset),
        )

    def delete_history(self, session_id: str):
        with self.store.db:
            self.store.db.execute(
                "DELETE FROM memories WHERE owner=? AND source_session=?",
                (self.owner, session_id),
            )
            self.store.db.execute(
                "DELETE FROM sessions WHERE owner=? AND id=?", (self.owner, session_id)
            )
