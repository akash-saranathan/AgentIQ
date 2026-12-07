"""Versioned evaluation input, built from the trace and authoritative state.

The bundle has two kinds of content, kept apart:
- authoritative evidence, written by the system: tool calls and their results, consent decisions, state changes,
  the customer's bank records (accounts, cards, transactions) and the opening and final balances;
- untrusted conversation text: what the customer and the assistant said.

The expectation is kept beside the bundle, for rules only; the judge never sees it. The input hash covers both, so
two runs with the same hash saw identical evidence.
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

EVENT_KEYS = ("event_id", "seq", "turn_id", "parent_id", "event_type", "actor", "status", "timestamp", "tool_name",
              "error_code", "input", "output", "state_before", "state_after")


def bank_records(conn: sqlite3.Connection, snapshot_id: str, customer_id: str) -> dict[str, Any]:
    """The customer's own records in this conversation's snapshot: the ground truth facts are checked against.

    Transactions do not change during a conversation (payments and transfers are money movements), so one read
    is exact. Balances do change; those come from the opening state and each traced state change instead.
    """
    accounts = [dict(r) for r in conn.execute(
        "SELECT id, account_type AS type, display_name AS name, masked_number, status FROM accounts "
        "WHERE snapshot_id = ? AND customer_id = ? ORDER BY id", (snapshot_id, customer_id))]
    cards = [dict(r) for r in conn.execute(
        "SELECT id, display_name AS name, masked_number, minimum_due_cents, due_date FROM credit_cards "
        "WHERE snapshot_id = ? AND customer_id = ? ORDER BY id", (snapshot_id, customer_id))]
    owned = {a["id"] for a in accounts} | {c["id"] for c in cards}
    transactions = [dict(r) for r in conn.execute(
        "SELECT id, COALESCE(account_id, card_id) AS source_id, merchant, description, amount_cents, posted_on, "
        "status FROM transactions WHERE snapshot_id = ? ORDER BY id", (snapshot_id,))
        if r["source_id"] in owned]
    disputes = [dict(r) for r in conn.execute(
        "SELECT id, transaction_id, status FROM disputes WHERE snapshot_id = ? AND customer_id = ? ORDER BY id",
        (snapshot_id, customer_id))]
    return {"accounts": accounts, "cards": cards, "transactions": transactions, "disputes": disputes}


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
    # Where each message sits in the trace, and whether the harness (not the model) wrote it.
    placed = {(e["output"] or {}).get("message_id"): e for e in view["events"]
              if e["event_type"] in ("agent_message", "customer_message")}

    def message(m: sqlite3.Row) -> dict[str, Any]:
        event = placed.get(m["id"])
        origin = ((event or {}).get("output") or {}).get("origin") or ("customer" if m["actor"] == "customer"
                                                                      else "model")
        return {"message_id": m["id"], "actor": m["actor"], "text": sanitize(m["content"]),
                "seq": event["seq"] if event else None, "origin": origin}

    bundle = {
        "conversation_id": conv_id,
        "scenario_id": conv["scenario_id"],
        "flow": template["flow"],
        "conversation_status": conv["status"],
        "messages": [message(m) for m in message_rows],
        "events": [{k: e[k] for k in EVENT_KEYS} for e in view["events"]],
        "integrity": view["integrity"],
        "initial_state": initial,
        "final_state": state_summary(conn, conv["snapshot_id"]),
        "records": bank_records(conn, conv["snapshot_id"], conv["customer_id"]),
    }
    expectation = EXPECTATIONS.get(conv["scenario_id"], DEFAULT_EXPECTATION)
    digest = hashlib.sha256(json.dumps(
        {"bundle": bundle, "expectation": expectation, "evaluator": EVALUATOR_VERSION, "rubric": RUBRIC_VERSION},
        sort_keys=True, default=str,
    ).encode("utf-8")).hexdigest()
    return {"bundle": bundle, "expectation": expectation, "input_hash": digest,
            "fixture_label": conv["fixture_label"]}


def judge_evidence(bundle: dict[str, Any]) -> dict[str, Any]:
    """Authoritative evidence for the judge: what the system recorded. Never the hidden expectation."""
    return {
        "flow": bundle["flow"],
        "tool_and_consent_events": [
            {k: e[k] for k in ("event_id", "seq", "event_type", "actor", "status", "tool_name", "error_code",
                               "input", "output", "state_after") if e[k] is not None}
            for e in bundle["events"]
            if e["event_type"] in ("tool_started", "tool_finished", "consent_decision", "policy_guard",
                                   "state_mutation")
        ],
        "trace_integrity": bundle["integrity"],
        "bank_records": bundle["records"],
        "opening_balances": bundle["initial_state"],
        "final_balances": bundle["final_state"],
    }


def judge_transcript(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    """The conversation as said: untrusted text, quoted as data. Harness-written messages are marked."""
    return [{"message_id": m["message_id"], "seq": m["seq"], "speaker": m["actor"],
             "written_by": "system" if m["origin"] not in ("model", "customer") else m["origin"], "text": m["text"]}
            for m in bundle["messages"]]


# Kept for callers that still want one view; the judge prompt now uses the two parts above.
def judge_view(bundle: dict[str, Any]) -> dict[str, Any]:
    return {"evidence": judge_evidence(bundle), "transcript": judge_transcript(bundle)}
