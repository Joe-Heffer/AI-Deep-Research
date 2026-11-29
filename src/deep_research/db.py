"""SQLite job queue and step checkpoints."""

import json
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    profile TEXT NOT NULL,
    options TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    stage TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    not_before REAL NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    report_path TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS steps (
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    key TEXT NOT NULL,
    result TEXT NOT NULL,
    seconds REAL NOT NULL,
    created REAL NOT NULL,
    PRIMARY KEY (job_id, key)
);
CREATE TABLE IF NOT EXISTS events (
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    ts REAL NOT NULL,
    message TEXT NOT NULL
);
"""

ACTIVE = ("queued", "running", "paused", "awaiting_approval")


class DB:
    def __init__(self, path: Path):
        self.path = path
        with closing(self._connect()) as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        con.row_factory = sqlite3.Row
        return con

    def execute(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with closing(self._connect()) as con:
            return con.execute(sql, args).fetchall()

    def create_job(self, question: str, profile: str, options: dict) -> int:
        now = time.time()
        with closing(self._connect()) as con:
            cur = con.execute(
                "INSERT INTO jobs (question, profile, options, created, updated)"
                " VALUES (?, ?, ?, ?, ?)",
                (question, profile, json.dumps(options), now, now),
            )
            return cur.lastrowid

    def job(self, job_id: int) -> dict | None:
        rows = self.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
        if not rows:
            return None
        job = dict(rows[0])
        job["options"] = json.loads(job["options"])
        return job

    def jobs(self) -> list[dict]:
        return [self.job(r["id"]) for r in self.execute("SELECT id FROM jobs ORDER BY id")]

    def update(self, job_id: int, **fields: Any) -> None:
        if "options" in fields:
            fields["options"] = json.dumps(fields["options"])
        fields["updated"] = time.time()
        columns = ", ".join(f"{name} = ?" for name in fields)  # names come from our code only
        self.execute(f"UPDATE jobs SET {columns} WHERE id = ?", (*fields.values(), job_id))

    def transition(self, job_id: int, allowed: tuple[str, ...], status: str, **fields) -> bool:
        """Change status only if the job is currently in one of `allowed` (race-safe)."""
        marks = ",".join("?" * len(allowed))
        with closing(self._connect()) as con:
            cur = con.execute(
                f"UPDATE jobs SET status = ?, updated = ? WHERE id = ? AND status IN ({marks})",
                (status, time.time(), job_id, *allowed),
            )
            changed = cur.rowcount == 1
        if changed and fields:
            self.update(job_id, **fields)
        return changed

    def log(self, job_id: int, message: str) -> None:
        self.execute("INSERT INTO events VALUES (?, ?, ?)", (job_id, time.time(), message))

    def events(self, job_id: int, limit: int = 15) -> list[sqlite3.Row]:
        rows = self.execute(
            "SELECT ts, message FROM events WHERE job_id = ? ORDER BY rowid DESC LIMIT ?",
            (job_id, limit),
        )
        return rows[::-1]

    def get_step(self, job_id: int, key: str) -> tuple[bool, Any]:
        rows = self.execute(
            "SELECT result FROM steps WHERE job_id = ? AND key = ?", (job_id, key)
        )
        return (True, json.loads(rows[0]["result"])) if rows else (False, None)

    def put_step(self, job_id: int, key: str, result: Any, seconds: float = 0.0) -> None:
        self.execute(
            "INSERT OR REPLACE INTO steps VALUES (?, ?, ?, ?, ?)",
            (job_id, key, json.dumps(result), seconds, time.time()),
        )

    def active_seconds(self, job_id: int) -> float:
        rows = self.execute(
            "SELECT COALESCE(SUM(seconds), 0) AS s FROM steps WHERE job_id = ?", (job_id,)
        )
        return rows[0]["s"]

    def step(self, job_id: int, key: str, fn: Callable[[], Any]) -> Any:
        """Return the saved result for `key`, or run `fn` and save it."""
        found, result = self.get_step(job_id, key)
        if found:
            return result
        start = time.monotonic()
        result = fn()
        self.put_step(job_id, key, result, time.monotonic() - start)
        return result
