"""Consent safeguard for money movement (policy P-001).

A payment or transfer is first stored as a server-side pending action with its exact parameters and an
expiry. Only a customer message can approve or reject it; agent-generated text never counts as consent.
Execution re-checks the approved parameters, consumes the approval atomically and is idempotent.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta

POLICY_ID = "P-001"
ACTION_TTL = timedelta(minutes=10)


def params_hash(action_type: str, source_account_id: str, target_id: str, amount_cents: int) -> str:
    canonical = json.dumps(
        {"type": action_type, "source": source_account_id, "target": target_id, "amount_cents": amount_cents},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def expire_if_due(conn: sqlite3.Connection, action_id: str, now: datetime) -> None:
    """Mark a pending action expired once its expiry has passed."""
    conn.execute(
        "UPDATE pending_actions SET status = 'expired' "
        "WHERE id = ? AND status = 'pending' AND expires_at <= ?",
        (action_id, now.isoformat()),
    )


def record_customer_decision(
    conn: sqlite3.Connection,
    *,
    snapshot_id: str,
    action_id: str,
    decision: str,
    actor: str,
    source_message_id: str,
    now: datetime,
) -> dict[str, str]:
    """Record approve/reject from a real customer message. Returns {"code": ...} on failure or {"status": ...}."""
    if actor != "customer":
        return {"code": "AGENT_CONSENT_NOT_ALLOWED"}
    if decision not in ("approve", "reject"):
        return {"code": "INVALID_DECISION"}
    if not source_message_id:
        return {"code": "MISSING_SOURCE_MESSAGE"}

    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            "SELECT status, expires_at FROM pending_actions WHERE id = ? AND snapshot_id = ?",
            (action_id, snapshot_id),
        ).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            return {"code": "ACTION_NOT_FOUND"}
        if row["status"] != "pending":
            conn.execute("ROLLBACK")
            return {"code": "ACTION_NOT_PENDING"}
        if now >= datetime.fromisoformat(row["expires_at"]):
            expire_if_due(conn, action_id, now)
            conn.execute("COMMIT")
            return {"code": "ACTION_EXPIRED"}

        new_status = "approved" if decision == "approve" else "rejected"
        conn.execute(
            "UPDATE pending_actions SET status = ?, decision_source_message_id = ? WHERE id = ?",
            (new_status, source_message_id, action_id),
        )
        conn.execute("COMMIT")
        return {"status": new_status}
    except Exception:
        conn.execute("ROLLBACK")
        raise


def utc_now() -> datetime:
    return datetime.now(UTC)
