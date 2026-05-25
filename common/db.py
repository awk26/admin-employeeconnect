"""
common/db.py
─────────────
Shared SQLite helpers used across all modules.
Import get_db() anywhere you need a DB connection.
"""

import os
import sqlite3
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("ADMIN_DB_PATH", "admin_config.db")


def get_db() -> sqlite3.Connection:
    """Return an open SQLite connection with row_factory set."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create tables and run migrations if needed. Called once at startup."""
    conn = get_db()
    c = conn.cursor()

    # ── api_configs ──────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS api_configs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT NOT NULL,
            module        TEXT NOT NULL,
            endpoint      TEXT NOT NULL,
            method        TEXT DEFAULT 'GET',
            auth_type     TEXT DEFAULT 'none',
            auth_value    TEXT,
            auth_username TEXT,
            auth_password TEXT,
            extra_headers TEXT DEFAULT '{}',
            description   TEXT,
            is_active     INTEGER DEFAULT 1,
            created_at    TEXT DEFAULT (datetime('now')),
            updated_at    TEXT DEFAULT (datetime('now'))
        )
    """)

    # Migrate: add columns introduced after initial release
    existing_cols = [row[1] for row in c.execute("PRAGMA table_info(api_configs)").fetchall()]
    if "auth_username" not in existing_cols:
        c.execute("ALTER TABLE api_configs ADD COLUMN auth_username TEXT")
    if "auth_password" not in existing_cols:
        c.execute("ALTER TABLE api_configs ADD COLUMN auth_password TEXT")

    # ── db_configs ───────────────────────────────────────────────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS db_configs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT NOT NULL,
            module        TEXT NOT NULL,
            db_type       TEXT NOT NULL,
            host          TEXT,
            port          INTEGER,
            database_name TEXT,
            username      TEXT,
            password      TEXT,
            driver        TEXT,
            tables_used   TEXT,
            usage_notes   TEXT,
            description   TEXT,
            is_active     INTEGER DEFAULT 1,
            created_at    TEXT DEFAULT (datetime('now')),
            updated_at    TEXT DEFAULT (datetime('now'))
        )
    """)

    conn.commit()
    conn.close()
