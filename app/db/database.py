"""SQLite connection and schema initialization."""

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS opportunities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL CHECK (type IN ('job', 'hackathon')),
    company TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN (
        'Applied', 'Registered', 'Shortlisted', 'Round Scheduled',
        'Submitted', 'Completed', 'Selected', 'Rejected', 'No Response'
    )),
    round TEXT NOT NULL DEFAULT '',
    next_step TEXT NOT NULL DEFAULT '',
    due_at TEXT NOT NULL DEFAULT '',
    calendar_event_id TEXT NOT NULL DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_opportunities_company_role
    ON opportunities (LOWER(company), LOWER(role));

CREATE TABLE IF NOT EXISTS updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    source_message_id TEXT NOT NULL UNIQUE,
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    remind_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    sent_at TEXT DEFAULT NULL,
    UNIQUE (opportunity_id, kind, remind_at),
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS pending_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT DEFAULT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    input_summary TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    result TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seen_messages (
    source_message_id TEXT PRIMARY KEY,
    outcome TEXT NOT NULL,
    seen_at TEXT NOT NULL
);
"""


def init_db(db_path: str) -> None:
    """Create parent directory if needed and initialize all SQLite tables."""
    if db_path != ":memory:":
        parent = os.path.dirname(db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate_opportunities_table(conn)


def _migrate_opportunities_table(conn: sqlite3.Connection) -> None:
    """Ensure existing databases have is_demo, location, and 'Completed' status in CHECK."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(opportunities)").fetchall()}
    if "is_demo" not in cols:
        conn.execute("ALTER TABLE opportunities ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
    if "location" not in cols:
        conn.execute("ALTER TABLE opportunities ADD COLUMN location TEXT NOT NULL DEFAULT ''")
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='opportunities'"
    ).fetchone()
    if row and "'Completed'" not in (row["sql"] or ""):
        conn.executescript(
            """
            PRAGMA foreign_keys = OFF;
            CREATE TABLE opportunities_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL CHECK (type IN ('job', 'hackathon')),
                company TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                platform TEXT NOT NULL DEFAULT '',
                link TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK (status IN (
                    'Applied', 'Registered', 'Shortlisted', 'Round Scheduled',
                    'Submitted', 'Completed', 'Selected', 'Rejected', 'No Response'
                )),
                round TEXT NOT NULL DEFAULT '',
                next_step TEXT NOT NULL DEFAULT '',
                due_at TEXT NOT NULL DEFAULT '',
                calendar_event_id TEXT NOT NULL DEFAULT '',
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO opportunities_new (
                id, type, company, role, location, platform, link, status,
                round, next_step, due_at, calendar_event_id, is_demo, created_at, updated_at
            )
            SELECT
                id, type, company, role, location, platform, link, status,
                round, next_step, due_at, calendar_event_id, is_demo, created_at, updated_at
            FROM opportunities;
            DROP TABLE opportunities;
            ALTER TABLE opportunities_new RENAME TO opportunities;
            CREATE INDEX IF NOT EXISTS idx_opportunities_company_role
                ON opportunities (LOWER(company), LOWER(role));
            PRAGMA foreign_keys = ON;
            """
        )


@contextmanager
def get_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys and Row factory enabled."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
