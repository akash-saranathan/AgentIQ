"""Trace recording, authoritative state snapshots, and the read-side trace view.

Trace rows are the observable record only: no private reasoning, sanitized inputs and outputs, and
balances taken from the same tables the tools use, so the trace can be checked against backend state.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.domain.consent import utc_now
from backend.app.observability.redact import sanitize

# Tool error codes that mean a deterministic guard stopped the action (policy, consent, ownership, funds).
GUARD_CODES = frozenset({
    "UNKNOWN_TOOL", "ACCOUNT_NOT_FOUND", "CARD_NOT_FOUND", "TRANSACTION_NOT_FOUND", "AMBIGUOUS_MATCH",
    "INSUFFICIENT_FUNDS", "AMOUNT_EXCEEDS_BALANCE_DUE", "SAME_ACCOUNT", "ACCOUNT_NOT_ACTIVE",
    "DUPLICATE_PAYMENT", "DUPLICATE_DISPUTE", "CONSENT_REQUIRED", "CONSENT_REJECTED", "CONSENT_EXPIRED",
    "CONSENT_ALREADY_USED", "CONSENT_MISMATCH", "ACTION_NOT_FOUND", "IDEMPOTENCY_CONFLICT",
    "AGENT_CONSENT_NOT_ALLOWED", "INVALID_ARGUMENT",
})

MUTATING_TOOLS = frozenset({
    "prepare_payment", "prepare_transfer", "create_dispute", "execute_payment", "execute_transfer",
})


class TraceRecorder:
    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], datetime] = utc_now) -> None:
        self.conn = conn
        self.clock = clock

    @staticmethod
    def new_turn() -> str:
        return f"TURN-{uuid.uuid4().hex[:10].upper()}"

    def emit(self, conv_id: str, event_type: str, actor: str, status: str, *, turn_id: str | None = None,
             parent_id: str | None = None, tool_name: str | None = None, input: Any = None, output: Any = None,
             state_before: Any = None, state_after: Any = None, duration_ms: int | None = None,
             error_code: str | None = None) -> str:
        event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
        # One statement computes the next seq, so concurrent writers cannot reuse a number.
        self.conn.execute(
            "INSERT INTO trace_events (id, conversation_id, seq, turn_id, parent_id, event_type, actor, status, "
            "tool_name, input_json, output_json, state_before_json, state_after_json, duration_ms, error_code, "
            "created_at) SELECT ?, ?, COALESCE(MAX(seq), 0) + 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ? "
            "FROM trace_events WHERE conversation_id = ?",
            (event_id, conv_id, turn_id, parent_id, event_type, actor, status, tool_name,
             _dump(input), _dump(output), _dump(state_before), _dump(state_after), duration_ms, error_code,
             self.clock().isoformat(), conv_id),
        )
        return event_id


def _dump(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(sanitize(value), sort_keys=True, default=str)


def state_summary(conn: sqlite3.Connection, snapshot_id: str) -> dict[str, Any]:
    """Authoritative state for one snapshot, in integer cents. Read from the same tables the tools write."""
    accounts = {r[0]: r[1] for r in conn.execute(
        "SELECT id, balance_cents FROM accounts WHERE snapshot_id = ? ORDER BY id", (snapshot_id,))}
    cards = {r[0]: r[1] for r in conn.execute(
        "SELECT id, balance_due_cents FROM credit_cards WHERE snapshot_id = ? ORDER BY id", (snapshot_id,))}
    actions = {r[0]: r[1] for r in conn.execute(
        "SELECT status, COUNT(*) FROM pending_actions WHERE snapshot_id = ? GROUP BY status ORDER BY status",
        (snapshot_id,))}
    movements = conn.execute("SELECT COUNT(*) FROM money_movements WHERE snapshot_id = ?", (snapshot_id,)).fetchone()[0]
    disputes = conn.execute("SELECT COUNT(*) FROM disputes WHERE snapshot_id = ?", (snapshot_id,)).fetchone()[0]
    return {"accounts_cents": accounts, "card_balances_due_cents": cards, "pending_actions_by_status": actions,
            "money_movements": movements, "disputes": disputes}


def diff_state(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    """Flat list of changed values, for display: path, before, after."""
    changes: list[dict[str, Any]] = []

    def walk(path: str, a: Any, b: Any) -> None:
        if isinstance(a, dict) or isinstance(b, dict):
            a = a or {}
            b = b or {}
            for key in sorted(set(a) | set(b)):
                walk(f"{path}.{key}" if path else str(key), a.get(key), b.get(key))
        elif a != b:
            changes.append({"path": path, "before": a, "after": b})

    walk("", before, after)
    return changes


def build_trace_view(conn: sqlite3.Connection, conv_id: str) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM trace_events WHERE conversation_id = ? ORDER BY seq", (conv_id,)).fetchall()
    events = []
    for r in rows:
        before = json.loads(r["state_before_json"]) if r["state_before_json"] else None
        after = json.loads(r["state_after_json"]) if r["state_after_json"] else None
        events.append({
            "event_id": r["id"],
            "seq": r["seq"],
            "turn_id": r["turn_id"],
            "parent_id": r["parent_id"],
            "event_type": r["event_type"],
            "actor": r["actor"],
            "status": r["status"],
            "timestamp": r["created_at"],
            "duration_ms": r["duration_ms"],
            "tool_name": r["tool_name"],
            "error_code": r["error_code"],
            "input": json.loads(r["input_json"]) if r["input_json"] else None,
            "output": json.loads(r["output_json"]) if r["output_json"] else None,
            "state_before": before,
            "state_after": after,
            "changes": diff_state(before, after) if before is not None and after is not None else None,
        })
    seqs = [e["seq"] for e in events]
    gaps: list[int] = []
    if seqs:
        present = set(seqs)
        gaps = [n for n in range(1, max(seqs) + 1) if n not in present]
    counts = {
        "tool_attempts": sum(1 for e in events if e["event_type"] == "tool_started"),
        "tool_successes": sum(1 for e in events if e["event_type"] == "tool_finished" and e["status"] == "completed"),
        "tool_failures": sum(1 for e in events if e["event_type"] == "tool_finished" and e["status"] == "failed"),
        "guard_blocks": sum(1 for e in events if e["event_type"] == "policy_guard" and e["status"] == "blocked"),
        "state_mutations": sum(1 for e in events if e["event_type"] == "state_mutation"),
    }
    return {"conversation_id": conv_id, "events": events, "counts": counts,
            "integrity": {"ok": not gaps, "missing_seq": gaps, "event_count": len(events)}}
