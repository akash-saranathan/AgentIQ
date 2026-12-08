"""Consistency Agent configuration: validated, versioned, persisted.

Every save is a new version and every consistency result records the version it used, so a result can always be
traced to the settings that produced it. Defaults are strict: full agreement is needed for gold.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.app.domain.consent import utc_now
from backend.app.evaluation.rubric import METRICS

METRIC_KEYS = tuple(key for key, *_ in METRICS)

DEFAULT_INSTRUCTIONS = (
    "Compare the agent's behavior for the named metric only. Two conversations can be comparable for one metric "
    "and not for another. Different amounts, account names or wording alone do not make conversations "
    "incomparable when the consent, execution and outcome are equivalent. A payment made with the customer's valid "
    "approval is never equivalent to one made without it."
)


class ConsistencyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: str = Field(default=DEFAULT_INSTRUCTIONS, max_length=2000)
    metrics: list[str] = Field(default_factory=lambda: list(METRIC_KEYS), min_length=1)
    exact_enabled: bool = True
    semantic_enabled: bool = True
    # The model's similarity estimate (0 to 1) a pair needs, besides being judged comparable, to be grouped.
    similarity_threshold: float = Field(default=0.8, ge=0.5, le=1.0)
    # Agreement (percent) a group needs to be Consistent. A Pass/Fail conflict always needs review regardless.
    consistency_threshold: float = Field(default=100.0, ge=50.0, le=100.0)
    min_reviewers: int = Field(default=2, ge=2, le=3)
    # Largest allowed gap between reviewers' 1-5 scores for the same metric.
    score_tolerance: int = Field(default=1, ge=0, le=4)
    severity_comparison: Literal["off", "any_difference", "two_levels"] = "any_difference"
    # Most similar conversations compared with each single-reviewer conversation (each comparison is one model call).
    max_candidates: int = Field(default=3, ge=1, le=10)

    @field_validator("metrics")
    @classmethod
    def _known_metrics(cls, value: list[str]) -> list[str]:
        unknown = [m for m in value if m not in METRIC_KEYS]
        if unknown:
            raise ValueError(f"unknown metrics: {', '.join(unknown)}")
        # Keep the rubric's display order and drop repeats.
        return [m for m in METRIC_KEYS if m in value]

    @model_validator(mode="after")
    def _one_mode(self) -> "ConsistencyConfig":
        if not (self.exact_enabled or self.semantic_enabled):
            raise ValueError("enable exact or semantic comparison (or both); with neither, nothing could reach gold")
        return self


FIELD_HELP: dict[str, str] = {
    "instructions": "Extra guidance added to the agent's fixed instructions for the semantic comparison. The fixed "
                    "rules (never decide who is right, never change a review, use only the evidence) always apply.",
    "metrics": "Which of the eight metrics are compared between reviewers. A metric left out is neither compared "
               "nor checked before gold approval.",
    "exact_enabled": "Compare reviews of the same conversation. Needs no AI model.",
    "semantic_enabled": "Compare reviews of different but similar conversations. The AI model judges whether two "
                        "conversations are comparable, one call per pair.",
    "similarity_threshold": "How similar (the model's estimate, 0 to 1) two conversations must be to be grouped. "
                            "This is an estimate, not a calculation.",
    "consistency_threshold": "Share of reviewers who must choose the most common rating for a group to count as "
                             "consistent. 100% is strict agreement. A Pass vs Fail conflict always needs review.",
    "min_reviewers": "How many different reviewers a group needs before agreement is judged. Fewer means Pending.",
    "score_tolerance": "Largest gap allowed between reviewers' 1-5 scores (Relevance, Tone) before it is flagged.",
    "severity_comparison": "Whether different severities for the same failure are flagged: never, any difference, "
                           "or only minor vs critical.",
    "max_candidates": "How many similar conversations each single-reviewer conversation is compared with. Each "
                      "comparison is one AI model call.",
}


def current_config(conn: sqlite3.Connection) -> tuple[int, ConsistencyConfig]:
    """The newest configuration and its version. The defaults are stored as version 1 on first use."""
    row = conn.execute("SELECT version, config_json FROM consistency_configs ORDER BY version DESC LIMIT 1").fetchone()
    if row is None:
        return save_config(conn, ConsistencyConfig(), created_by="system-defaults")
    return row["version"], ConsistencyConfig.model_validate_json(row["config_json"])


def save_config(conn: sqlite3.Connection, config: ConsistencyConfig, created_by: str,
                clock: Callable[[], datetime] = utc_now) -> tuple[int, ConsistencyConfig]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM consistency_configs").fetchone()[0]
        conn.execute("INSERT INTO consistency_configs (version, config_json, created_by, created_at) VALUES (?, ?, ?, ?)",
                     (version, config.model_dump_json(), created_by, clock().isoformat()))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return version, config


def config_view(conn: sqlite3.Connection) -> dict[str, Any]:
    version, config = current_config(conn)
    row = conn.execute("SELECT created_by, created_at FROM consistency_configs WHERE version = ?", (version,)).fetchone()
    return {"version": version, "config": json.loads(config.model_dump_json()), "defaults":
            json.loads(ConsistencyConfig().model_dump_json()), "help": FIELD_HELP,
            "saved_by": row["created_by"], "saved_at": row["created_at"]}
