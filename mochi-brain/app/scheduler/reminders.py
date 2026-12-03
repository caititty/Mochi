import time
from datetime import UTC, datetime
from uuid import uuid4


class Reminders:
    def __init__(self, store, owner):
        self.store, self.owner = store, owner

    def list(self):
        return self.store.rows(
            "SELECT id,title,due,status FROM reminders WHERE owner=? ORDER BY due,id LIMIT 50",
            (self.owner,),
        )

    def propose(self, title, due):
        now = time.time()
        if not title.strip() or not now < due <= now + 366 * 86400:
            raise ValueError("Reminder time must be in the next 366 days")
        if (
            self.store.db.execute(
                "SELECT count(*) FROM reminders WHERE owner=?", (self.owner,)
            ).fetchone()[0]
            >= 100
        ):
            raise ValueError("Reminder limit reached")
        identity = str(uuid4())
        with self.store.db:
            self.store.db.execute(
                "INSERT INTO reminders VALUES (?,?,?,?,?,?)",
                (identity, self.owner, title, due, "pending", now),
            )
        return identity

    def decide(self, identity, op):
        row = self.store.one(
            "SELECT status,due FROM reminders WHERE owner=? AND id=?", (self.owner, identity)
        )
        if op == "confirm":
            if row["status"] != "pending" or row["due"] <= time.time():
                raise ValueError("Reminder expired or already changed")
            status = "active"
        elif op == "ack":
            if row["status"] not in {"active", "delivered"} or row["due"] > time.time():
                raise ValueError("Reminder is not due")
            status = "delivered"
        else:
            status = "cancelled"
        with self.store.db:
            self.store.db.execute(
                "UPDATE reminders SET status=? WHERE owner=? AND id=?",
                (status, self.owner, identity),
            )

    def due(self):
        rows = self.store.rows(
            "SELECT id,title,due FROM reminders WHERE owner=? "
            "AND status='active' AND due<=? ORDER BY due LIMIT 5",
            (self.owner, time.time()),
        )
        return [
            {**row, "due_at": datetime.fromtimestamp(row["due"], UTC).isoformat()} for row in rows
        ]
