"""Persistent archive metadata and discovered link relationships."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS urls (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'downloaded', 'skipped', 'failed')),
    depth INTEGER NOT NULL CHECK (depth >= 0),
    discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TEXT,
    http_status INTEGER,
    error_message TEXT
);
CREATE TABLE IF NOT EXISTS files (
    url_id INTEGER PRIMARY KEY REFERENCES urls(id),
    filename TEXT NOT NULL,
    local_path TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    sha256 TEXT NOT NULL,
    downloaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS links (
    source_url_id INTEGER NOT NULL REFERENCES urls(id),
    target_url_id INTEGER NOT NULL REFERENCES urls(id),
    link_type TEXT NOT NULL,
    PRIMARY KEY (source_url_id, target_url_id, link_type)
);
CREATE INDEX IF NOT EXISTS links_target_idx ON links(target_url_id);
CREATE INDEX IF NOT EXISTS urls_status_idx ON urls(status);
"""


def open_database(path: Path) -> sqlite3.Connection:
    """Open an archive database; the caller owns the connection."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
    except BaseException:
        conn.close()
        raise
    return conn


def discover_url(conn: sqlite3.Connection, url: str, depth: int) -> int:
    """Register a URL without resetting an existing download."""
    with conn:
        row = conn.execute(
            """INSERT INTO urls(url, depth) VALUES (?, ?)
            ON CONFLICT(url) DO UPDATE SET depth = min(depth, excluded.depth)
            RETURNING id""",
            (url, depth),
        ).fetchone()
    return row[0]


def record_link(
    conn: sqlite3.Connection, source_id: int, target_id: int, link_type: str
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO links VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
            (source_id, target_id, link_type),
        )
