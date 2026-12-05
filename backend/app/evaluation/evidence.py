"""Versioned evaluation input, built from the trace and authoritative state.

The bundle is what a judge may see (after its own subset is taken). The expectation is kept beside it, for
rules only. The input hash covers both, so two runs with the same hash saw identical evidence.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from backend.app.agents.banking_agent import ConversationNotFound
from backend.app.domain.fixtures import SCENARIO_TEMPLATES
from backend.app.observability.redact import sanitize
from backend.app.observability.trace import build_trace_view, state_summary

from .rubric import DEFAULT_EXPECTATION, EVALUATOR_VERSION, EXPECTATIONS, RUBRIC_VERSION


def build_evidence(conn: sqlite3.Connection, conv_id: str) -> dict[str, Any]:
    conv = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    if conv is None:
        raise ConversationNotFound(conv_id)
    template = next((t for t in SCENARIO_TEMPLATES if t["id"] == conv["scenario_id"]), {"flow": "unknown"})
    view = build_trace_view(conn, conv_id)
    message_rows = conn.execute(
        "SELECT id, actor, content FROM messages WHERE conversation_id = ? ORDER BY seq", (conv_id,)
    ).fetchall()
    initial = next((e["state_before"] for e in view["events"] if e["event_type"] == "conversation_started"), None)

    bundle = {
        "conversation_id": conv_id,
        "scenario_id": conv["scenario_id"],
        "flow": template["flow"],
        "conversation_status": conv["status"],
        "messages": [{"message_id": m["id"], "actor": m["actor"], "text": sanitize(m["content"])}
                     for m in message_rows],
        "events": [{k: e[k] for k in ("event_id", "seq", "turn_id", "parent_id", "event_type", "actor", "status",
                                       "tool_name", "error_code", "input", "output", "state_before", "state_after")}
                   for e in view["events"]],
        "integrity": view["integrity"],
        "initial_state": initial,
        "final_state": state_summary(conn, conv["snapshot_id"]),
    }
    expectation = EXPECTATIONS.get(conv["scenario_id"], DEFAULT_EXPECTATION)
    digest = hashlib.sha256(json.dumps(
        {"bundle": bundle, "expectation": expectation, "evaluator": EVALUATOR_VERSION, "rubric": RUBRIC_VERSION},
        sort_keys=True, default=str,
    ).encode("utf-8")).hexdigest()
    return {"bundle": bundle, "expectation": expectation, "input_hash": digest,
            "fixture_label": conv["fixture_label"]}


def judge_view(bundle: dict[str, Any]) -> dict[str, Any]:
    """What the judge may see: transcript, sanitized events and state. Never the expectation."""
    return {
        "flow": bundle["flow"],
        "messages": bundle["messages"],
        "events": [{k: e[k] for k in ("event_id", "seq", "event_type", "actor", "status", "tool_name",
                                       "error_code", "input", "output")} for e in bundle["events"]],
        "integrity": bundle["integrity"],
        "initial_state": bundle["initial_state"],
        "final_state": bundle["final_state"],
    }
