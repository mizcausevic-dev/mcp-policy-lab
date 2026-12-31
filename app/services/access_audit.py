"""Local HTTP access history. Store only bounded, server-owned labels."""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from fastapi import Request

DIRECTORY = Path(__file__).resolve().parents[2] / ".data"
MAX_EVENTS = 10000  # Per actor, so anonymous requests cannot push out operator rows.
MAX_AGE = 30 * 86400
# SQLite allows one writer. Threads wait here in turn; left to the database lock, they poll it
# and can time out. The database timeout still covers a second process.
_WRITE_LOCK = threading.Lock()
WRITE_WAIT = 10


def record_access(request: Request, actor: str, status: int) -> None:
    # Failed authentication never routes. Never log a submitted URL or identifier.
    endpoint = request.scope.get("endpoint")
    route = getattr(endpoint, "__name__", "unmatched")
    method = request.method if request.method in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"} else "OTHER"
    if actor not in {"operator", "anonymous"}:
        raise ValueError("Unexpected audit actor")
    if not isinstance(route, str) or len(route) > 64 or not route.isidentifier():
        route = "unmatched"

    DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    path = DIRECTORY / "access.sqlite3"
    if DIRECTORY.is_symlink() or path.is_symlink():
        raise OSError("Unsafe audit path")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise OSError("Unexpected audit file")
    if not _WRITE_LOCK.acquire(timeout=WRITE_WAIT):
        raise TimeoutError("Audit writer is busy")
    try:
        now = int(time.time())
        with closing(sqlite3.connect(path, timeout=2)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS access_events (
                id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
                timestamp_utc INTEGER NOT NULL, actor TEXT NOT NULL,
                method TEXT NOT NULL, route TEXT NOT NULL, status INTEGER NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS by_time ON access_events(timestamp_utc)")
            db.execute("DELETE FROM access_events WHERE timestamp_utc < ?", (now - MAX_AGE,))
            db.execute("""INSERT INTO access_events
                (event_id, timestamp_utc, actor, method, route, status) VALUES (?, ?, ?, ?, ?, ?)""",
                (uuid.uuid4().hex, now, actor, method, route, status))
            db.execute("""DELETE FROM access_events WHERE actor = ? AND id <=
                (SELECT id FROM access_events WHERE actor = ? ORDER BY id DESC LIMIT 1 OFFSET ?)""",
                (actor, actor, MAX_EVENTS))
    finally:
        _WRITE_LOCK.release()
