"""SQLite connection helpers and a small forward-only migration runner."""

from __future__ import annotations

import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
# A migration containing this line runs with foreign keys off (see migrate()).
FOREIGN_KEYS_OFF_MARKER = "-- requires: foreign_keys_off"


def connect(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    # Autocommit mode: business code controls transactions explicitly (BEGIN IMMEDIATE ... COMMIT).
    conn = sqlite3.connect(database_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    # Write-ahead log: readers (such as the live run stream) do not wait for writers, and a commit no longer
    # creates and deletes a journal file (about 13x faster on Windows). NORMAL sync is safe with WAL; at worst
    # the last commits before a power loss are lost, never a corrupt database (D-097).
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _migration_files() -> list[tuple[int, str, Path]]:
    found = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        prefix, _, _ = path.stem.partition("_")
        found.append((int(prefix), path.stem, path))
    return found


def split_sql(script: str) -> list[str]:
    """Split a migration file into statements, one statement per execute().

    Whole-line ``--`` comments are dropped first. A statement ends when SQLite itself considers the text complete
    (``sqlite3.complete_statement``), so trigger bodies (BEGIN ... END) and ';' inside string literals are handled.
    Put each statement on its own lines: two statements on one line are not split.
    """
    statements: list[str] = []
    buffer: list[str] = []
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        buffer.append(line)
        text = "\n".join(buffer).strip()
        if text and sqlite3.complete_statement(text):
            statements.append(text.rstrip(";").rstrip())
            buffer = []
    tail = "\n".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply pending migrations in version order. Returns the names applied in this call."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY,"
        " name TEXT NOT NULL,"
        " applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')))"
    )
    applied_versions = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    applied: list[str] = []
    for version, name, path in _migration_files():
        if version in applied_versions:
            continue
        script = path.read_text(encoding="utf-8")
        # Rebuilding a table that others reference (SQLite's documented 12-step ALTER) needs foreign keys off, or
        # DROP TABLE would cascade-delete the children. The pragma only works outside a transaction, so the
        # migration opts in with a marker line, and every reference is checked before the commit.
        rebuild = FOREIGN_KEYS_OFF_MARKER in script
        if rebuild:
            conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.execute("BEGIN")
            for statement in split_sql(script):
                conn.execute(statement)
            if rebuild:
                broken = conn.execute("PRAGMA foreign_key_check").fetchall()
                if broken:
                    raise sqlite3.IntegrityError(f"{name} left {len(broken)} broken foreign key reference(s)")
            conn.execute("INSERT INTO schema_migrations (version, name) VALUES (?, ?)", (version, name))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            if rebuild:
                conn.execute("PRAGMA foreign_keys = ON")
        applied.append(name)
    return applied
