"""Small helpers around SQLite. One database file holds everything."""
import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create any tables that don't exist yet. Safe to run more than once."""
    db = get_db()
    schema = (Path(__file__).parent / "schema.sql").read_text()
    db.executescript(schema)
    _add_missing_columns(db)
    db.commit()


# Columns added after the first release. Older databases get them on startup,
# so nobody has to start over when the app is updated.
NEW_COLUMNS = [
    ("users", "invite_id", "INTEGER REFERENCES invites(id)"),
    ("users", "founding_member", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "bio", "TEXT NOT NULL DEFAULT ''"),
    ("users", "helps_with", "TEXT NOT NULL DEFAULT ''"),  # comma-separated, see directory.HELP
    ("users", "languages", "TEXT NOT NULL DEFAULT ''"),
    ("users", "in_directory", "INTEGER NOT NULL DEFAULT 0"),
    ("posts", "kind", "TEXT NOT NULL DEFAULT 'post'"),  # post | city_answer
    ("posts", "hold_rule", "TEXT NOT NULL DEFAULT ''"),
    ("posts", "source_note", "TEXT NOT NULL DEFAULT ''"),  # how the author knows
    ("project_comments", "other_side", "TEXT NOT NULL DEFAULT ''"),
    ("news", "label", "TEXT NOT NULL DEFAULT 'report'"),  # see news.LABELS
]


def _add_missing_columns(db):
    for table, column, decl in NEW_COLUMNS:
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if column not in have:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def get_setting(key, default=""):
    row = query("SELECT value FROM settings WHERE key = ?", (key,), one=True)
    return row["value"] if row else default


def set_setting(key, value):
    execute("INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
