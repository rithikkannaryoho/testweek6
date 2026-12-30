import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent / "testweek6.db"      # tests point this at their own file
_READY = set()

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, user_id TEXT, task TEXT, status TEXT, state TEXT, answer TEXT,
                                 created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, timestamp TEXT NOT NULL,
                                      step INTEGER NOT NULL, thought TEXT, action TEXT NOT NULL, action_input TEXT, observation TEXT,
                                      tokens INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_audit_run ON audit_log (run_id, step);
CREATE TABLE IF NOT EXISTS pending_actions (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, tool TEXT NOT NULL,
                                            args TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING', created_at TEXT NOT NULL,
                                            tool_call_id TEXT, decided_by TEXT, decided_at TEXT, reason TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS email_drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, text TEXT, created_at TEXT, sent_at TEXT);
CREATE TABLE IF NOT EXISTS refunds (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL UNIQUE, amount REAL NOT NULL, created_at TEXT);
CREATE TABLE IF NOT EXISTS run_limits (user_id TEXT NOT NULL, ts REAL NOT NULL);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn():
    fresh = not Path(DB).exists()
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        if fresh or str(DB) not in _READY:
            c.executescript(SCHEMA)
            _READY.add(str(DB))
        yield c
        c.commit()
    finally:
        c.close()