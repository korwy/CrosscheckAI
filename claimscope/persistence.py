"""Transactional SQLite checkpoints for a single workspace."""

from __future__ import annotations

import json
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, work: str):
        self.directory = Path(work).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "claimscope.sqlite3"
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, deps TEXT NOT NULL,
                    payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                    result TEXT, attempts INTEGER NOT NULL DEFAULT 0,
                    seconds REAL NOT NULL DEFAULT 0, tokens INTEGER NOT NULL DEFAULT 0,
                    error TEXT, reserved INTEGER NOT NULL DEFAULT 0,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    estimated_tokens INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS decisions (
                    id TEXT PRIMARY KEY, decision TEXT NOT NULL
                );
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
            for column in ("input_tokens", "output_tokens", "estimated_tokens"):
                if column not in columns:
                    db.execute(f"ALTER TABLE tasks ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
            if "estimated_tokens" not in columns:
                db.execute("""UPDATE tasks SET estimated_tokens=MAX(0,tokens-input_tokens-output_tokens)
                              WHERE status!='done'""")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA journal_mode=WAL")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def get(self, key, default=None):
        with self.connection() as db:
            row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key, value):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, json.dumps(value)))

    def add(self, id, kind, deps, payload):
        with self.connection() as db:
            db.execute(
                "INSERT OR IGNORE INTO tasks(id,kind,deps,payload) VALUES (?,?,?,?)",
                (id, kind, json.dumps(deps), json.dumps(payload)),
            )

    def refresh_match(self, deps, payload):
        """Invalidate the local match cache when its inputs change."""
        with self.connection() as db:
            row = db.execute("SELECT payload, deps FROM tasks WHERE id='match'").fetchone()
            if row and (json.loads(row[0]) != payload or json.loads(row[1]) != deps):
                db.execute(
                    """UPDATE tasks SET payload=?, deps=?, status='pending',
                              result=NULL, error=NULL WHERE id='match'""",
                    (json.dumps(payload), json.dumps(deps)),
                )
            elif not row:
                db.execute(
                    "INSERT INTO tasks(id,kind,deps,payload) VALUES ('match','match',?,?)",
                    (json.dumps(deps), json.dumps(payload)),
                )

    def tasks(self):
        with self.connection() as db:
            rows = db.execute("SELECT * FROM tasks ORDER BY rowid").fetchall()
        result = []
        for row in rows:
            task = dict(row)
            for key in ("deps", "payload", "result"):
                if task[key] is not None:
                    task[key] = json.loads(task[key])
            result.append(task)
        return result

    def recover(self):
        # A crashed call may have consumed its entire reservation.
        with self.connection() as db:
            db.execute("""UPDATE tasks SET status='pending', tokens=tokens+reserved,
                          estimated_tokens=estimated_tokens+reserved, reserved=0, error='Interrupted invocation recovered'
                          WHERE status='running'""")
            db.execute("UPDATE tasks SET status='pending' WHERE status IN ('failed','blocked')")

    def start(self, id, reserve, budget, max_calls):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            calls = db.execute(
                "SELECT COALESCE(SUM(attempts),0) FROM tasks WHERE kind!='match'"
            ).fetchone()[0]
            kind = db.execute("SELECT kind FROM tasks WHERE id=?", (id,)).fetchone()[0]
            if kind != "match" and calls >= max_calls:
                db.execute(
                    "UPDATE tasks SET status='blocked',error=? WHERE id=?",
                    (
                        "Provider call limit exhausted. Inspect usage and explicitly raise max_calls before resuming.",
                        id,
                    ),
                )
                return False
            used = db.execute("SELECT COALESCE(SUM(tokens+reserved),0) FROM tasks").fetchone()[0]
            if budget is not None and used + reserve > budget:
                db.execute(
                    "UPDATE tasks SET status='blocked',error=? WHERE id=?",
                    (
                        "Token budget exhausted. Review reservations and set a sufficient budget before resuming.",
                        id,
                    ),
                )
                return False
            db.execute(
                """UPDATE tasks SET status='running',attempts=attempts+1,
                          reserved=?,error=NULL WHERE id=?""",
                (reserve, id),
            )
        return True

    def finish(
        self,
        id,
        result,
        seconds,
        tokens,
        error=None,
        input_tokens=0,
        output_tokens=0,
        estimated_tokens=0,
    ):
        with self.connection() as db:
            db.execute(
                """UPDATE tasks SET status=?,result=?,seconds=seconds+?,
                          tokens=tokens+?,reserved=0,error=?, input_tokens=input_tokens+?,
                          output_tokens=output_tokens+?, estimated_tokens=estimated_tokens+? WHERE id=?""",
                (
                    "failed" if error else "done",
                    json.dumps(result) if result is not None else None,
                    seconds,
                    tokens,
                    error,
                    input_tokens,
                    output_tokens,
                    estimated_tokens,
                    id,
                ),
            )

    def decide(self, id, decision):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO decisions VALUES (?,?)", (id, decision))

    def decisions(self):
        with self.connection() as db:
            return dict(db.execute("SELECT id,decision FROM decisions").fetchall())


class RunLock:
    """Prevent simultaneous orchestrators from recovering each other's in-flight tasks."""

    def __init__(self, work):
        self.path = Path(work).resolve() / ".claimscope.lock"
        self.file = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("a+b")
        try:
            if sys.platform == "win32":
                import msvcrt

                # Windows locks a byte range starting at the current offset.
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.file.close()
            raise RuntimeError(
                "This workspace already has an active run or cannot be locked"
            ) from exc
        return self

    def __exit__(self, *args):
        # The operating system releases the lock on close, including after a crash.
        if self.file is not None:
            self.file.close()
