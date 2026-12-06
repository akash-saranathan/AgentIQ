"""Saved test customer configurations and their versions.

- Create gives version 1. Saving changes needs the latest version number (optimistic check); a stale save is
  refused. Saving an unchanged configuration adds no version.
- Versions are immutable (database triggers). Duplicating copies one version into a new configuration.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.domain.consent import utc_now

from .config import CUSTOMER_PROMPT_VERSION, TestAgentConfig, customer_instructions


class ConfigNotFound(LookupError):
    pass


class VersionConflict(Exception):
    def __init__(self, current: int) -> None:
        super().__init__(f"latest version is {current}")
        self.current = current


def _canonical(config: TestAgentConfig) -> str:
    return json.dumps(config.model_dump(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _insert_version(conn: sqlite3.Connection, config_id: str, version: int, config: TestAgentConfig,
                    now: str) -> None:
    text = _canonical(config)
    conn.execute(
        "INSERT INTO test_agent_config_versions (config_id, version, name, scenario_id, persona, config_json, "
        "config_hash, prompt_version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (config_id, version, config.name, config.scenario_id, config.persona, text,
         hashlib.sha256(text.encode("utf-8")).hexdigest(), CUSTOMER_PROMPT_VERSION, now),
    )


def create(conn: sqlite3.Connection, config: TestAgentConfig, clock: Callable[[], datetime] = utc_now,
           duplicated_from: str | None = None) -> dict[str, Any]:
    config_id = f"TAC-{uuid.uuid4().hex[:10].upper()}"
    now = clock().isoformat()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("INSERT INTO test_agent_configs (id, latest_version, duplicated_from, created_at, updated_at) "
                     "VALUES (?, 1, ?, ?, ?)", (config_id, duplicated_from, now, now))
        _insert_version(conn, config_id, 1, config, now)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"created": True, **get(conn, config_id)}


def save_version(conn: sqlite3.Connection, config_id: str, base_version: int, config: TestAgentConfig,
                 clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    now = clock().isoformat()
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute("SELECT latest_version FROM test_agent_configs WHERE id = ?", (config_id,)).fetchone()
        if row is None:
            raise ConfigNotFound(config_id)
        latest = row["latest_version"]
        if base_version != latest:
            raise VersionConflict(latest)
        current = conn.execute("SELECT config_hash FROM test_agent_config_versions WHERE config_id = ? "
                               "AND version = ?", (config_id, latest)).fetchone()
        unchanged = current["config_hash"] == hashlib.sha256(_canonical(config).encode("utf-8")).hexdigest()
        if not unchanged:
            _insert_version(conn, config_id, latest + 1, config, now)
            conn.execute("UPDATE test_agent_configs SET latest_version = ?, updated_at = ? WHERE id = ?",
                         (latest + 1, now, config_id))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"created": not unchanged, **get(conn, config_id)}


def duplicate(conn: sqlite3.Connection, config_id: str, version: int | None = None,
              clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    source = get(conn, config_id, version)
    copy = TestAgentConfig.model_validate({**source["config"], "name": f"Copy of {source['config']['name']}"[:80]})
    return create(conn, copy, clock, duplicated_from=f"{config_id}@v{source['version']}")


def load_config(conn: sqlite3.Connection, config_id: str, version: int | None = None) -> tuple[TestAgentConfig, int]:
    """The exact configuration a run uses, with its version number."""
    detail = get(conn, config_id, version)
    return TestAgentConfig.model_validate(detail["config"]), detail["version"]


def get(conn: sqlite3.Connection, config_id: str, version: int | None = None) -> dict[str, Any]:
    head = conn.execute("SELECT * FROM test_agent_configs WHERE id = ?", (config_id,)).fetchone()
    if head is None:
        raise ConfigNotFound(config_id)
    wanted = head["latest_version"] if version is None else version
    row = conn.execute("SELECT * FROM test_agent_config_versions WHERE config_id = ? AND version = ?",
                       (config_id, wanted)).fetchone()
    if row is None:
        raise ConfigNotFound(f"{config_id}@v{wanted}")
    config = TestAgentConfig.model_validate_json(row["config_json"])
    versions = conn.execute("SELECT version, name, created_at FROM test_agent_config_versions WHERE config_id = ? "
                            "ORDER BY version DESC", (config_id,)).fetchall()
    return {
        "config_id": config_id,
        "version": row["version"],
        "latest_version": head["latest_version"],
        "run_ref": f"{config_id}@v{row['version']}",
        "config": config.model_dump(),
        "config_hash": row["config_hash"],
        "prompt_version": row["prompt_version"],
        "instructions": customer_instructions(config),
        "duplicated_from": head["duplicated_from"],
        "created_at": row["created_at"],
        "versions": [dict(v) for v in versions],
    }


def list_configs(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT c.id, c.latest_version, c.updated_at, v.name, v.scenario_id, v.persona "
        "FROM test_agent_configs c JOIN test_agent_config_versions v "
        "ON v.config_id = c.id AND v.version = c.latest_version ORDER BY c.updated_at DESC, c.id").fetchall()
    return [{"config_id": r["id"], "latest_version": r["latest_version"], "updated_at": r["updated_at"],
             "name": r["name"], "scenario_id": r["scenario_id"], "persona": r["persona"]} for r in rows]
