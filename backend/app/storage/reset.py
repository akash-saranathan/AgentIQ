"""Demo reset: remove every stored record so the demo starts again from its fixtures (Phase 12, D-113).

What it keeps: the schema and its migration history, and the code-defined fixtures (banking data is copied into a
fresh snapshot for each new conversation; the review cases and both illustrative dashboard datasets are rebuilt
from fixed seeds on the next visit to their tab). What it removes: every conversation, trace, evaluation, review,
gold record, test customer, test run and dashboard record.

Gold records and test-customer versions are append-only: triggers refuse to change or delete them. The reset is
the one deliberate exception, so it drops those triggers, deletes, and creates them again, all in one transaction:
a failure leaves the database exactly as it was, triggers included.
"""

from __future__ import annotations

import sqlite3
from contextlib import ExitStack
from typing import Any

from backend.app.analytics import seed_preprod, seed_production
from backend.app.annotation import seed as review_seed
from backend.app.consistency import demo as consistency_demo
from backend.app.consistency import engine as consistency_engine

KEEP = {"schema_migrations"}


class ResetRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        if r[0] not in KEEP]


def reset_demo(conn: sqlite3.Connection) -> dict[str, Any]:
    """Delete every record. Refused while a test run is queued or running. Returns the rows removed per table."""
    # Seeding runs under these locks; holding them means no dataset is half-built while its rows are deleted.
    with ExitStack() as locks:
        for lock in (review_seed._SEED_LOCK, seed_preprod._SEED_LOCK, seed_production._SEED_LOCK,
                     consistency_demo._LOCK, consistency_engine._LOCK):
            locks.enter_context(lock)
        conn.execute("PRAGMA foreign_keys = OFF")  # children and parents go together; order does not matter
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                active = conn.execute(
                    "SELECT COUNT(*) FROM test_runs WHERE status IN ('queued', 'running')").fetchone()[0]
                if active:
                    raise ResetRefused("RUNS_ACTIVE", f"{active} test run{'s are' if active != 1 else ' is'} still "
                                       "in progress. Stop or wait for it in Live Testing, then reset.")
                triggers = conn.execute(
                    "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND sql IS NOT NULL").fetchall()
                for name, _ in triggers:
                    conn.execute(f'DROP TRIGGER "{name}"')
                removed = {}
                for table in _tables(conn):
                    removed[table] = conn.execute(f'DELETE FROM "{table}"').rowcount
                for _, sql in triggers:
                    conn.execute(sql)
                if conn.execute("PRAGMA foreign_key_check").fetchall():
                    raise RuntimeError("reset left a broken reference")  # cannot happen when every table is empty
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
    return {"removed": {t: n for t, n in removed.items() if n}, "total": sum(removed.values())}
