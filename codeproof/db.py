"""SQLite storage. Fingerprints and reports are kept, source code is not."""
from __future__ import annotations

import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    digest TEXT NOT NULL,
    file_count INTEGER NOT NULL,
    sections TEXT NOT NULL,
    report TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    wallet TEXT,
    tx_hash TEXT,
    block_number INTEGER,
    chain_id INTEGER,
    registered_at INTEGER
);

CREATE UNIQUE INDEX IF NOT EXISTS one_registration_per_digest
    ON projects(digest) WHERE tx_hash IS NOT NULL;
"""


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


# Columns added after the first release. Older databases get them on startup.
# pending_wallet, salt and commitment hold a commit-reveal registration in progress.
ADDED_COLUMNS = {
    "pending_wallet": "TEXT",
    "salt": "TEXT",
    "commitment": "TEXT",
    "commit_tx": "TEXT",
    # Each file's path and content hash (JSON), for single-file proofs. No source code.
    "files": "TEXT",
}


def init_db(path: str) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        existing = {row[1] for row in connection.execute("PRAGMA table_info(projects)")}
        for column, kind in ADDED_COLUMNS.items():
            if column not in existing:
                connection.execute(f"ALTER TABLE projects ADD COLUMN {column} {kind}")
        connection.commit()
    finally:
        connection.close()
