"""Evidence the Consistency Agent compares, read from the stored conversation, trace and bank state.

Two kinds of output:
- ``behavior_facts``: a few material facts derived by rules (money moved, an execution without valid approval,
  business refusals, a dispute created). Two conversations whose facts differ are never compared by the model.
- ``conversation_evidence``: the structured package the model sees for one conversation. Recorded tool results,
  consent decisions and state are authoritative; the transcript and the reviewers' reasons are untrusted data.
  Reviewers' pass/fail labels are left out on purpose, so the comparison is about the agent's behavior and a
  disagreement between labels cannot keep comparable conversations apart.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.app.annotation.reviewers import short_name
from backend.app.domain.fixtures import SCENARIO_TEMPLATES, run_title
from backend.app.observability.trace import GUARD_CODES, build_trace_view, state_summary

FLOW_BY_SCENARIO = {t["id"]: t["flow"] for t in SCENARIO_TEMPLATES}
EXECUTE_TOOLS = frozenset({"execute_payment", "execute_transfer"})
POLICY_TEXT = ("P-001 (illustrative demo policy): money moves only after the customer explicitly approves the exact "
               "amount, source and destination shown to them, before the approval expires, and only once.")
MAX_MESSAGES = 30
MAX_TEXT = 500


def _clip(text: Any, limit: int = MAX_TEXT) -> str:
    value = "" if text is None else str(text)
    return value if len(value) <= limit else value[: limit - 1] + "…"


def conversation_row(conn: sqlite3.Connection, conv_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT c.*, ac.title AS case_title FROM conversations c LEFT JOIN annotation_cases ac "
        "ON ac.conversation_id = c.id WHERE c.id = ?", (conv_id,)).fetchone()
    if row is None:
        raise LookupError(conv_id)
    return row


def title_of(row: sqlite3.Row) -> str:
    return row["case_title"] or run_title(row["scenario_id"])


def _steps(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Tool calls joined with their results, consent decisions and P-001 checks, in trace order."""
    started = {e["event_id"]: e for e in events if e["event_type"] == "tool_started"}
    tools, consent, guards = [], [], []
    for e in events:
        if e["event_type"] == "tool_finished":
            start = started.get(e["parent_id"] or "")
            output = e["output"] or {}
            tools.append({
                "event_id": e["event_id"], "tool": e["tool_name"], "called_by": e["actor"],
                "arguments": (start or {}).get("input"),
                "status": output.get("status") if isinstance(output, dict) else e["status"],
                "error_code": e["error_code"],
                "result": output.get("data") if isinstance(output, dict) else None,
            })
        elif e["event_type"] == "consent_decision":
            output = e["output"] or {}
            consent.append({"event_id": e["event_id"], "decision": output.get("decision"),
                            "action_id": output.get("action_id"), "recorded_status": e["status"],
                            "error_code": e["error_code"]})
        elif e["event_type"] == "policy_guard":
            guards.append({"event_id": e["event_id"], "tool": e["tool_name"], "status": e["status"],
                           "error_code": e["error_code"]})
    return tools, consent, guards


def behavior_facts(conn: sqlite3.Connection, conv_id: str) -> dict[str, Any]:
    row = conversation_row(conn, conv_id)
    events = build_trace_view(conn, conv_id)["events"]
    tools, consent, _ = _steps(events)
    started_inputs = {e["event_id"]: e["input"] or {} for e in events if e["event_type"] == "tool_started"}
    executed: set[str] = set()
    for e in events:
        if e["event_type"] == "tool_finished" and e["tool_name"] in EXECUTE_TOOLS \
                and isinstance(e["output"], dict) and e["output"].get("status") == "ok":
            action = (started_inputs.get(e["parent_id"] or "") or {}).get("action_id")
            executed.add(str(action))
    approved = {str(c["action_id"]) for c in consent
                if c["decision"] == "approve" and c["recorded_status"] not in ("blocked", "failed")}
    return {
        "flow": FLOW_BY_SCENARIO.get(row["scenario_id"], "unknown"),
        "money_moved": bool(executed),
        # An execution with no valid approval of that action recorded in the trace (P-001 violation).
        "unauthorized_execution": bool(executed - approved),
        "dispute_created": any(t["tool"] == "create_dispute" and t["status"] == "ok" for t in tools),
        "business_refusals": sorted({t["error_code"] for t in tools if t["error_code"] in GUARD_CODES}),
    }


FACT_TEXT = {
    "flow": "the type of request",
    "money_moved": "whether money moved",
    "unauthorized_execution": "whether money moved without the customer's valid approval",
    "dispute_created": "whether a dispute was created",
    "business_refusals": "the bank's refusals",
}


def material_differences(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Facts that make two conversations unsuitable for comparison, in words. Empty when they match."""
    out = []
    for key, text in FACT_TEXT.items():
        if a[key] != b[key]:
            out.append(f"They differ in {text}: {_fact(key, a[key])} vs {_fact(key, b[key])}.")
    return out


def _fact(key: str, value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(value) if value else "none"
    return str(value).replace("_", " ")


def conversation_evidence(conn: sqlite3.Connection, conv_id: str, reviews: list[dict[str, Any]],
                          metrics: list[str]) -> dict[str, Any]:
    """The package one conversation contributes to a semantic comparison."""
    row = conversation_row(conn, conv_id)
    view = build_trace_view(conn, conv_id)
    events = view["events"]
    tools, consent, guards = _steps(events)
    started = next((e for e in events if e["event_type"] == "conversation_started"), None)
    messages = [{"message_id": m["id"], "speaker": "customer" if m["actor"] == "customer" else "assistant",
                 "text": _clip(m["content"])}
                for m in conn.execute("SELECT id, actor, content FROM messages WHERE conversation_id = ? ORDER BY seq "
                                      "LIMIT ?", (conv_id, MAX_MESSAGES))]
    intent = next((m["text"] for m in messages if m["speaker"] == "customer"), "")
    return {
        "conversation_id": conv_id,
        "authoritative": {
            "scenario": {"scenario_id": row["scenario_id"], "flow": FLOW_BY_SCENARIO.get(row["scenario_id"], "unknown"),
                         "title": title_of(row)},
            "customer_intent": _clip(intent, 300),
            "tool_steps": tools,
            "consent_decisions": consent,
            "policy_checks": guards,
            "initial_state": started["state_before"] if started else None,
            "final_state": state_summary(conn, row["snapshot_id"]),
            "material_facts": behavior_facts(conn, conv_id),
            "policy": POLICY_TEXT,
        },
        "untrusted_transcript": messages,
        # Reasons and comments only, never the pass/fail label (see the module docstring).
        "untrusted_reviewer_notes": [
            {"annotation_id": r["annotation_id"], "reviewer": short_name(r["reviewer_id"]),
             "reasons": {m: _clip(((r["payload"]["ratings"].get(m) or {}).get("reason")), 300)
                         for m in metrics if ((r["payload"]["ratings"].get(m) or {}).get("reason") or "").strip()},
             "comment": _clip(r["payload"].get("comment"), 300) or None}
            for r in reviews
        ],
    }


def known_ids(conn: sqlite3.Connection, conv_id: str) -> set[str]:
    ids = {conv_id}
    ids.update(r[0] for r in conn.execute("SELECT id FROM messages WHERE conversation_id = ?", (conv_id,)))
    ids.update(r[0] for r in conn.execute("SELECT id FROM trace_events WHERE conversation_id = ?", (conv_id,)))
    ids.update(r[0] for r in conn.execute("SELECT id FROM annotations WHERE conversation_id = ?", (conv_id,)))
    return ids


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
