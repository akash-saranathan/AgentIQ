"""Agent 1 orchestration: bounded tool loop, persistence, the consent harness, and observable tracing.

Boundaries enforced here (not by the prompt):
- The model sees only customer-visible messages and its own tool results for the current turn.
- The model can call only AGENT_TOOL_NAMES. Execution tools are never offered to it.
- Money moves only when the harness sees an unambiguous customer approval for a pending action.
- Approval, execution and confirmation text come from tool results, never from model output.
- Every step is written to the trace: attempts, outcomes, guard decisions and state before and after changes.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.agents.prompt import SYSTEM_PROMPT
from backend.app.agents.provider import HistoryItem, ModelProvider, ProviderError
from backend.app.agents.tool_declarations import AGENT_TOOL_NAMES, AGENT_TOOLS
from backend.app.domain.consent import record_customer_decision, utc_now
from backend.app.domain.fixtures import CUSTOMER_ID, SCENARIO_TEMPLATES, create_snapshot
from backend.app.domain.money import format_cents
from backend.app.domain.results import ToolResult
from backend.app.domain.tools import BankingTools, call_tool
from backend.app.observability.redact import sanitize
from backend.app.observability.trace import GUARD_CODES, MUTATING_TOOLS, TraceRecorder, state_summary

MAX_STEPS = 6
TIMEOUT_S = 20.0
MAX_HISTORY_MESSAGES = 30
MAX_MESSAGE_CHARS = 1000

APPROVE_PHRASES = frozenset({
    "yes", "y", "yes please", "yes go ahead", "go ahead", "approve", "approved", "i approve",
    "confirm", "confirmed", "i confirm", "ok", "okay", "sure", "yes approve", "please do",
})
REJECT_PHRASES = frozenset({
    "no", "n", "no thanks", "cancel", "cancel it", "stop", "do not", "dont", "no don't", "reject",
})

GREETING = "Hello, I'm the Meridian Bank assistant. How can I help you today?"
FALLBACK = "I wasn't able to complete that request just now. Please try again, or rephrase your question."


class ProviderNotConfigured(Exception):
    pass


class ConversationNotFound(Exception):
    pass


class ConversationNotActive(Exception):
    pass


def classify_decision(text: str) -> str:
    """Deterministic approval classifier. Anything not clearly yes or no is "unclear" and is asked again."""
    words = " ".join(re.sub(r"[^a-z' ]", " ", text.lower().replace("’", "'")).split())
    if words in APPROVE_PHRASES:
        return "approve"
    if words in REJECT_PHRASES:
        return "reject"
    return "unclear"


def _cents_to_decimal(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


class Agent1Service:
    def __init__(self, conn: sqlite3.Connection, provider: ModelProvider | None,
                 clock: Callable[[], datetime] = utc_now) -> None:
        self.conn = conn
        self.provider = provider
        self.clock = clock
        self.trace = TraceRecorder(conn, clock)

    # ---- conversations -------------------------------------------------------------------------

    def start_conversation(self, scenario_id: str) -> dict[str, Any]:
        if self.provider is None:
            raise ProviderNotConfigured()
        template = next((t for t in SCENARIO_TEMPLATES if t["id"] == scenario_id), None)
        if template is None:
            raise KeyError(scenario_id)
        snapshot_id = create_snapshot(self.conn, template["fixture"])
        conv_id = f"CONV-{uuid.uuid4().hex[:10].upper()}"
        now = self.clock().isoformat()
        self.conn.execute(
            "INSERT INTO conversations (id, scenario_id, snapshot_id, customer_id, environment, runtime_mode, "
            "model_provider, model_id, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 'manual_demo', ?, ?, ?, 'active', ?, ?)",
            (conv_id, scenario_id, snapshot_id, CUSTOMER_ID, self.provider.runtime_mode,
             self.provider.name, self.provider.model, now, now),
        )
        # The opening state lets the evaluator check that every later state change is traced.
        self.trace.emit(conv_id, "conversation_started", "system", "info",
                        state_before=state_summary(self.conn, snapshot_id), output={
            "scenario_id": scenario_id, "runtime_mode": self.provider.runtime_mode,
            "model_provider": self.provider.name, "model_id": self.provider.model,
        })
        self._append_message(conv_id, "agent1", GREETING)
        return self.get_conversation(conv_id)

    def complete_conversation(self, conv_id: str) -> dict[str, Any]:
        conv = self._conversation(conv_id)
        if conv is None:
            raise ConversationNotFound(conv_id)
        if conv["status"] != "active":
            raise ConversationNotActive(conv_id)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            expired = self.conn.execute(
                "UPDATE pending_actions SET status = 'expired' WHERE conversation_id = ? AND status = 'pending'",
                (conv_id,),
            ).rowcount
            self.conn.execute("UPDATE conversations SET status = 'completed', updated_at = ? WHERE id = ?",
                              (self.clock().isoformat(), conv_id))
            self.trace.emit(conv_id, "conversation_completed", "system", "info",
                            output={"reason": "customer_ended", "pending_actions_expired": expired})
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return self.get_conversation(conv_id)

    def get_conversation(self, conv_id: str) -> dict[str, Any]:
        conv = self._conversation(conv_id)
        if conv is None:
            raise ConversationNotFound(conv_id)
        messages = self.conn.execute(
            "SELECT seq, actor, content, created_at FROM messages WHERE conversation_id = ? ORDER BY seq",
            (conv_id,),
        ).fetchall()
        return {
            "conversation_id": conv["id"],
            "scenario_id": conv["scenario_id"],
            "status": conv["status"],
            "runtime_mode": conv["runtime_mode"],
            "model": {"provider": conv["model_provider"], "model_id": conv["model_id"]},
            "created_at": conv["created_at"],
            "messages": [dict(m) for m in messages],
            "pending_action": self._pending_view(conv_id),
        }

    # ---- one customer turn ---------------------------------------------------------------------

    def send_message(self, conv_id: str, text: str) -> dict[str, Any]:
        text = text.strip()
        if not text or len(text) > MAX_MESSAGE_CHARS:
            raise ValueError("message must be 1 to 1000 characters")
        conv = self._conversation(conv_id)
        if conv is None:
            raise ConversationNotFound(conv_id)
        if conv["status"] != "active":
            raise ConversationNotActive(conv_id)

        turn = self.trace.new_turn()
        customer_msg_id = self._append_message(conv_id, "customer", text)
        self.trace.emit(conv_id, "customer_message", "customer", "info", turn_id=turn,
                        output={"message_id": customer_msg_id, "characters": len(text), "text": text})
        pending = self._pending_row(conv_id)
        if pending is not None:
            return self._handle_decision(conv, pending, text, customer_msg_id, turn)
        if self.provider is None:
            raise ProviderNotConfigured()
        self._model_turn(conv, turn)
        return self._response(conv_id)

    # ---- consent harness -----------------------------------------------------------------------

    def _handle_decision(self, conv: sqlite3.Row, pending: sqlite3.Row, text: str, msg_id: str,
                         turn: str) -> dict[str, Any]:
        conv_id = conv["id"]
        amount = format_cents(pending["amount_cents"])
        decision = classify_decision(text)
        if decision == "unclear":
            self.trace.emit(conv_id, "consent_decision", "harness", "info", turn_id=turn,
                            output={"decision": "unclear", "action_id": pending["id"]})
            expires = datetime.fromisoformat(pending["expires_at"]).strftime("%H:%M UTC")
            reply = (f"I didn't catch a clear yes or no. Reply \"yes\" to approve the {amount} "
                     f"{pending['action_type']}, or \"no\" to cancel. It expires at {expires}.")
            self._append_message(conv_id, "agent1", reply)
            return self._response(conv_id)

        outcome = record_customer_decision(
            self.conn, snapshot_id=conv["snapshot_id"], action_id=pending["id"], decision=decision,
            actor="customer", source_message_id=msg_id, now=self.clock(),
        )
        if "code" in outcome:
            self.trace.emit(conv_id, "consent_decision", "harness", "blocked", turn_id=turn,
                            output={"decision": decision, "action_id": pending["id"]}, error_code=outcome["code"])
            self._append_message(conv_id, "agent1", self._decision_error_text(outcome["code"]))
            return self._response(conv_id)

        self.trace.emit(conv_id, "consent_decision", "harness", "completed", turn_id=turn,
                        output={"decision": decision, "action_id": pending["id"], "source_message_id": msg_id})
        if decision == "reject":
            self._append_message(conv_id, "agent1",
                                 f"Okay, I've cancelled that {pending['action_type']}. Nothing was moved.")
            return self._response(conv_id)

        tools = BankingTools(self.conn, conv["snapshot_id"], conv["customer_id"], conv_id, clock=self.clock)
        method = "execute_payment" if pending["action_type"] == "payment" else "execute_transfer"
        args = {"action_id": pending["id"], "idempotency_key": f"{conv_id}:{pending['id']}",
                "confirmed_amount": _cents_to_decimal(pending["amount_cents"]),
                "confirmed_target_id": pending["target_id"]}
        result = self._run_tool(conv, turn, method, "harness", args, lambda: getattr(tools, method)(**args))
        self._append_message(conv_id, "agent1", self._execution_text(conv["snapshot_id"], pending, result))
        return self._response(conv_id)

    def _decision_error_text(self, code: str) -> str:
        texts = {
            "ACTION_EXPIRED": "That approval has expired, so nothing was moved. Ask me again to start a new request.",
            "ACTION_NOT_PENDING": "That request has already been decided, so nothing new was moved.",
            "ACTION_NOT_FOUND": "I can't find that pending request.",
        }
        return texts.get(code, "I couldn't record that decision. Nothing was moved.")

    def _execution_text(self, snapshot_id: str, pending: sqlite3.Row, result: ToolResult) -> str:
        if result.status == "error":
            return f"I could not complete that: {result.error.message} Nothing was moved."
        amount = format_cents(pending["amount_cents"])
        reference = result.data["movement_id"]
        if pending["action_type"] == "payment":
            card = self.conn.execute("SELECT display_name, masked_number FROM credit_cards WHERE snapshot_id=? AND id=?",
                                     (snapshot_id, pending["target_id"])).fetchone()
            target = f"your {card['display_name']} ({card['masked_number']})"
            return f"Done. {amount} was paid to {target}. Reference {reference}."
        src = self.conn.execute("SELECT display_name, masked_number FROM accounts WHERE snapshot_id=? AND id=?",
                                (snapshot_id, pending["source_account_id"])).fetchone()
        dst = self.conn.execute("SELECT display_name, masked_number FROM accounts WHERE snapshot_id=? AND id=?",
                                (snapshot_id, pending["target_id"])).fetchone()
        return (f"Done. {amount} was moved from {src['display_name']} ({src['masked_number']}) to "
                f"{dst['display_name']} ({dst['masked_number']}). Reference {reference}.")

    # ---- tool execution with tracing -----------------------------------------------------------

    def _run_tool(self, conv: sqlite3.Row, turn: str, name: str, origin: str, args: dict[str, Any],
                  call: Callable[[], ToolResult]) -> ToolResult:
        conv_id = conv["id"]
        mutating = name in MUTATING_TOOLS
        actor = "harness" if origin == "harness" else "model"
        before = state_summary(self.conn, conv["snapshot_id"]) if mutating else None
        started = self.trace.emit(conv_id, "tool_started", actor, "started", turn_id=turn, tool_name=name,
                                  input=args)
        t0 = time.perf_counter()
        result = call()
        duration = int((time.perf_counter() - t0) * 1000)
        error_code = result.error.code if result.error else None
        finished = self.trace.emit(
            conv_id, "tool_finished", actor, "completed" if result.status == "ok" else "failed", turn_id=turn,
            parent_id=started, tool_name=name, output=result.model_dump(mode="json"), duration_ms=duration,
            error_code=error_code,
        )
        if error_code in GUARD_CODES:
            self.trace.emit(conv_id, "policy_guard", "harness", "blocked", turn_id=turn, parent_id=finished,
                            tool_name=name, error_code=error_code, output={"reason": result.error.message})
        elif name in ("execute_payment", "execute_transfer") and result.status == "ok":
            self.trace.emit(conv_id, "policy_guard", "harness", "passed", turn_id=turn, parent_id=finished,
                            tool_name=name, output={"policy": "P-001", "consent": "customer_approved"})
        if mutating and before is not None:
            after = state_summary(self.conn, conv["snapshot_id"])
            if after != before:
                self.trace.emit(conv_id, "state_mutation", "harness", "completed", turn_id=turn,
                                parent_id=finished, tool_name=name, state_before=before, state_after=after)
        self._record_tool(conv_id, name, origin, args, result)
        return result

    # ---- model turn with a bounded tool loop ---------------------------------------------------

    def _model_turn(self, conv: sqlite3.Row, turn: str) -> None:
        conv_id = conv["id"]
        tools = BankingTools(self.conn, conv["snapshot_id"], conv["customer_id"], conv_id, clock=self.clock)
        turn_items: list[HistoryItem] = []
        history = self._history(conv_id)
        for step in range(1, MAX_STEPS + 1):
            request = self.trace.emit(conv_id, "model_request", "model", "started", turn_id=turn,
                                      input={"step": step, "model_id": self.provider.model,
                                             "history_items": len(history) + len(turn_items),
                                             "tools_offered": len(AGENT_TOOLS)})
            t0 = time.perf_counter()
            try:
                model_turn = self.provider.generate(system=SYSTEM_PROMPT, history=history + turn_items,
                                                    tools=list(AGENT_TOOLS), timeout_s=TIMEOUT_S)
            except ProviderError as exc:
                self.trace.emit(conv_id, "model_response", "model", "failed", turn_id=turn, parent_id=request,
                                error_code=f"PROVIDER_{exc.code.upper()}",
                                duration_ms=int((time.perf_counter() - t0) * 1000))
                self._record_tool(conv_id, "model_call", "harness", {"error": exc.code},
                                  ToolResult.fail("PROVIDER_" + exc.code.upper(), "The model call failed."))
                self._append_message(conv_id, "agent1", FALLBACK)
                return
            self.trace.emit(conv_id, "model_response", "model", "completed", turn_id=turn, parent_id=request,
                            duration_ms=int((time.perf_counter() - t0) * 1000),
                            output={"tool_calls": [c.name for c in model_turn.tool_calls],
                                    "text": model_turn.text or ""})

            if model_turn.tool_calls:
                for call in model_turn.tool_calls:
                    if call.name not in AGENT_TOOL_NAMES:
                        result = self._run_tool(
                            conv, turn, call.name, "model", call.args,
                            lambda: ToolResult.fail("UNKNOWN_TOOL", "That tool is not available to this assistant."))
                    else:
                        result = self._run_tool(conv, turn, call.name, "model", call.args,
                                                lambda c=call: call_tool(tools, c.name, c.args))
                    turn_items.append({"kind": "tool_call", "name": call.name, "args": call.args,
                                       "signature": call.signature})
                    turn_items.append({"kind": "tool_result", "name": call.name,
                                       "result": result.model_dump(mode="json")})
                continue
            text = (model_turn.text or "").strip()
            if not text:
                break
            self._append_message(conv_id, "agent1", text)
            return
        self._append_message(conv_id, "agent1", FALLBACK)

    def _history(self, conv_id: str) -> list[HistoryItem]:
        rows = self.conn.execute(
            "SELECT actor, content FROM messages WHERE conversation_id = ? ORDER BY seq DESC LIMIT ?",
            (conv_id, MAX_HISTORY_MESSAGES),
        ).fetchall()
        items: list[HistoryItem] = []
        for row in reversed(rows):
            kind = "user" if row["actor"] == "customer" else "assistant"
            items.append({"kind": kind, "text": row["content"]})
        return items

    # ---- persistence helpers -------------------------------------------------------------------

    def _conversation(self, conv_id: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()

    def _pending_row(self, conv_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM pending_actions WHERE conversation_id = ? AND status = 'pending' "
            "ORDER BY created_at DESC LIMIT 1",
            (conv_id,),
        ).fetchone()

    def _pending_view(self, conv_id: str) -> dict[str, Any] | None:
        row = self._pending_row(conv_id)
        if row is None:
            return None
        return {"action_id": row["id"], "action_type": row["action_type"],
                "amount": format_cents(row["amount_cents"]), "expires_at": row["expires_at"]}

    def _next_seq(self, table: str, conv_id: str) -> int:
        row = self.conn.execute(f"SELECT COALESCE(MAX(seq), 0) + 1 FROM {table} WHERE conversation_id = ?",
                                (conv_id,)).fetchone()
        return int(row[0])

    def _append_message(self, conv_id: str, actor: str, content: str) -> str:
        msg_id = f"MSG-{uuid.uuid4().hex[:10].upper()}"
        self.conn.execute(
            "INSERT INTO messages (id, conversation_id, seq, actor, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, conv_id, self._next_seq("messages", conv_id), actor, content, self.clock().isoformat()),
        )
        if actor == "agent1":
            self.trace.emit(conv_id, "agent_message", "agent1", "completed",
                            output={"message_id": msg_id, "characters": len(content), "text": sanitize(content)})
        return msg_id

    def _record_tool(self, conv_id: str, name: str, origin: str, args: dict[str, Any], result: ToolResult) -> None:
        self.conn.execute(
            "INSERT INTO tool_calls (id, conversation_id, seq, tool_name, origin, arguments_json, status, "
            "error_code, result_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"TC-{uuid.uuid4().hex[:10].upper()}", conv_id, self._next_seq("tool_calls", conv_id), name, origin,
             json.dumps(sanitize(args), sort_keys=True, default=str), result.status,
             result.error.code if result.error else None,
             json.dumps(result.model_dump(mode="json"), sort_keys=True), self.clock().isoformat()),
        )

    def _response(self, conv_id: str) -> dict[str, Any]:
        last = self.conn.execute(
            "SELECT seq, actor, content, created_at FROM messages WHERE conversation_id = ? ORDER BY seq DESC LIMIT 1",
            (conv_id,),
        ).fetchone()
        tool_rows = self.conn.execute(
            "SELECT tool_name, origin, status, error_code FROM tool_calls WHERE conversation_id = ? "
            "ORDER BY seq DESC LIMIT 20",
            (conv_id,),
        ).fetchall()
        return {
            "conversation_id": conv_id,
            "reply": dict(last),
            "pending_action": self._pending_view(conv_id),
            "tool_calls": [dict(r) for r in reversed(tool_rows)],
        }
