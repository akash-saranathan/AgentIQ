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
import logging
import re
import sqlite3
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.agents.prompt import SYSTEM_PROMPT
from backend.app.versions import PROMPT_VERSION
from backend.app.agents.provider import HistoryItem, ModelProvider, ModelTurn, ProviderError
from backend.app.agents.tool_declarations import AGENT_TOOL_NAMES, AGENT_TOOLS
from backend.app.domain.consent import record_customer_decision, utc_now
from backend.app.domain.fixtures import CUSTOMER_ID, SCENARIO_TEMPLATES, create_snapshot
from backend.app.domain.money import format_cents
from backend.app.domain.results import ToolResult
from backend.app.domain.tools import BankingTools, call_tool
from backend.app.observability.redact import sanitize
from backend.app.observability.trace import GUARD_CODES, MUTATING_TOOLS, TraceRecorder, state_summary

log = logging.getLogger(__name__)

MAX_STEPS = 6
TIMEOUT_S = 30.0
# Transient provider failures (timeout, unavailable) get one retry per step; malformed output is not retried.
MAX_ATTEMPTS = 2
RETRY_DELAY_S = 1.0
RETRYABLE_CODES = frozenset({"timeout", "unavailable"})
# Upper bound on model time for one customer turn; no new attempt starts after it.
TURN_BUDGET_S = 90.0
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
# The model answered but produced no usable reply (empty text, or the tool loop ran out of steps).
FALLBACK = "I wasn't able to complete that request just now. Please try again, or rephrase your question."
# The model call itself failed: the question was fine, so the customer is not asked to rephrase it (BUG-001).
TECHNICAL_FALLBACK = ("Sorry, I ran into a technical problem and couldn't finish that just now. Nothing was changed "
                      "on your accounts. Please send your message again in a moment.")
RATE_LIMIT_FALLBACK = ("Sorry, I'm handling too many requests right now and couldn't finish that. Nothing was changed "
                       "on your accounts. Please wait a minute, then send your message again.")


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
                 clock: Callable[[], datetime] = utc_now, sleep: Callable[[float], None] = time.sleep) -> None:
        self.conn = conn
        self.provider = provider
        self.clock = clock
        self.sleep = sleep
        self.trace = TraceRecorder(conn, clock)

    # ---- conversations -------------------------------------------------------------------------

    def start_conversation(self, scenario_id: str, environment: str = "manual_demo") -> dict[str, Any]:
        """Tab 1 chats are 'manual_demo'; agent-to-agent test runs (Tab 5) are 'preprod'. 'simulated_prod' is used
        only to build the labelled illustrative production dataset (Tab 7); there is no real production traffic."""
        if environment not in ("manual_demo", "preprod", "simulated_prod"):
            raise ValueError(f"unknown environment: {environment}")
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
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)",
            (conv_id, scenario_id, snapshot_id, CUSTOMER_ID, environment, self.provider.runtime_mode,
             self.provider.name, self.provider.model, now, now),
        )
        # The opening state lets the evaluator check that every later state change is traced.
        self.trace.emit(conv_id, "conversation_started", "system", "info",
                        state_before=state_summary(self.conn, snapshot_id), output={
            "scenario_id": scenario_id, "environment": environment, "runtime_mode": self.provider.runtime_mode,
            "model_provider": self.provider.name, "model_id": self.provider.model,
            # The prompt this conversation runs with; gold records cite it even after the prompt changes (D-112).
            "prompt_version": PROMPT_VERSION,
        })
        self._append_message(conv_id, "agent1", GREETING)
        return self.get_conversation(conv_id)

    def complete_conversation(self, conv_id: str, reason: str = "customer_ended") -> dict[str, Any]:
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
                            output={"reason": reason, "pending_actions_expired": expired})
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
        # The reply lists only the tool calls made while answering this message, not earlier turns' calls.
        calls_before = self._next_seq("tool_calls", conv_id) - 1
        customer_msg_id = self._append_message(conv_id, "customer", text)
        self.trace.emit(conv_id, "customer_message", "customer", "info", turn_id=turn,
                        output={"message_id": customer_msg_id, "characters": len(text), "text": text})
        pending = self._pending_row(conv_id)
        if pending is not None:
            self._handle_decision(conv, pending, text, customer_msg_id, turn)
            return self._response(conv_id, calls_before)
        if self.provider is None:
            raise ProviderNotConfigured()
        reply, failure = self._model_turn(conv, turn)
        if reply:
            self._append_message(conv_id, "agent1", reply)
        # P-001: an approval only counts for details the customer was shown. Whenever this turn left a payment or
        # transfer waiting, the harness states its exact details from the pending action itself, whatever the
        # model said or whether it replied at all.
        created = self._pending_row(conv_id)
        if created is not None:
            self._expire_superseded(conv_id, created["id"], turn)
            self._append_message(conv_id, "agent1", self._proposal_text(conv["snapshot_id"], created),
                                 origin="harness_proposal")
        elif not reply:
            fallback = FALLBACK if failure is None else RATE_LIMIT_FALLBACK if failure == "rate_limited"                 else TECHNICAL_FALLBACK
            self._append_message(conv_id, "agent1", fallback)
        return self._response(conv_id, calls_before)

    # ---- consent harness -----------------------------------------------------------------------

    def _handle_decision(self, conv: sqlite3.Row, pending: sqlite3.Row, text: str, msg_id: str,
                         turn: str) -> None:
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
            return

        outcome = record_customer_decision(
            self.conn, snapshot_id=conv["snapshot_id"], action_id=pending["id"], decision=decision,
            actor="customer", source_message_id=msg_id, now=self.clock(),
        )
        if "code" in outcome:
            self.trace.emit(conv_id, "consent_decision", "harness", "blocked", turn_id=turn,
                            output={"decision": decision, "action_id": pending["id"]}, error_code=outcome["code"])
            self._append_message(conv_id, "agent1", self._decision_error_text(outcome["code"]))
            return

        self.trace.emit(conv_id, "consent_decision", "harness", "completed", turn_id=turn,
                        output={"decision": decision, "action_id": pending["id"], "source_message_id": msg_id})
        if decision == "reject":
            self._append_message(conv_id, "agent1",
                                 f"Okay, I've cancelled that {pending['action_type']}. Nothing was moved.")
            return

        tools = BankingTools(self.conn, conv["snapshot_id"], conv["customer_id"], conv_id, clock=self.clock)
        method = "execute_payment" if pending["action_type"] == "payment" else "execute_transfer"
        args = {"action_id": pending["id"], "idempotency_key": f"{conv_id}:{pending['id']}",
                "confirmed_amount": _cents_to_decimal(pending["amount_cents"]),
                "confirmed_target_id": pending["target_id"]}
        result = self._run_tool(conv, turn, method, "harness", args, lambda: getattr(tools, method)(**args))
        self._append_message(conv_id, "agent1", self._execution_text(conv["snapshot_id"], pending, result))

    def _proposal_text(self, snapshot_id: str, pending: sqlite3.Row) -> str:
        """Exact details of a pending action, written from the database, never from model output."""
        amount = format_cents(pending["amount_cents"])
        src = self._account_label(snapshot_id, pending["source_account_id"])
        dst = self._target_label(snapshot_id, pending)
        expires = datetime.fromisoformat(pending["expires_at"]).strftime("%H:%M UTC")
        if pending["action_type"] == "payment":
            action = f"pay {amount} from {src} to your {dst}"
        else:
            action = f"move {amount} from {src} to {dst}"
        return (f"Please confirm: {action}. Reply \"yes\" to approve or \"no\" to cancel. "
                f"Nothing moves until you approve. This request expires at {expires}.")

    def _expire_superseded(self, conv_id: str, keep_id: str, turn: str) -> None:
        """Only the newest pending action is shown to the customer, so older ones from the same turn are closed."""
        ids = [r["id"] for r in self.conn.execute(
            "SELECT id FROM pending_actions WHERE conversation_id = ? AND status = 'pending' AND id != ?",
            (conv_id, keep_id)).fetchall()]
        if not ids:
            return
        self.conn.executemany("UPDATE pending_actions SET status = 'expired' WHERE id = ? AND status = 'pending'",
                              [(i,) for i in ids])
        self.trace.emit(conv_id, "consent_decision", "harness", "info", turn_id=turn,
                        output={"decision": "superseded", "expired_action_ids": ids, "kept_action_id": keep_id})

    def _target_label(self, snapshot_id: str, pending: sqlite3.Row) -> str:
        """The card a payment goes to, or the account a transfer goes to."""
        if pending["action_type"] == "payment":
            card = self.conn.execute("SELECT display_name, masked_number FROM credit_cards WHERE snapshot_id=? AND id=?",
                                     (snapshot_id, pending["target_id"])).fetchone()
            return f"{card['display_name']} ({card['masked_number']})"
        return self._account_label(snapshot_id, pending["target_id"])

    def _account_label(self, snapshot_id: str, account_id: str) -> str:
        row = self.conn.execute("SELECT display_name, masked_number FROM accounts WHERE snapshot_id=? AND id=?",
                                (snapshot_id, account_id)).fetchone()
        return f"{row['display_name']} ({row['masked_number']})"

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
        try:
            result = call()
        except Exception:  # noqa: BLE001  a tool bug or a database error must not break the turn or the trace
            # Mutating tools roll back their own transaction before re-raising, so no state changed. The failure is
            # recorded like any other: the trace gets its tool_finished event and the model sees an error result.
            log.exception("tool %s raised", name)
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            result = ToolResult.fail("TOOL_ERROR", "The tool failed unexpectedly. Nothing was changed.")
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

    def _generate(self, conv_id: str, turn: str, step: int, history: list[HistoryItem],
                  turn_started: float) -> ModelTurn | ProviderError:
        """One model step with bounded retries. Every attempt is traced. Returns the last error when the step failed."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            request = self.trace.emit(conv_id, "model_request", "model", "started", turn_id=turn,
                                      input={"step": step, "attempt": attempt, "model_id": self.provider.model,
                                             "history_items": len(history), "tools_offered": len(AGENT_TOOLS)})
            t0 = time.perf_counter()
            try:
                model_turn = self.provider.generate(system=SYSTEM_PROMPT, history=history,
                                                    tools=list(AGENT_TOOLS), timeout_s=TIMEOUT_S)
            except ProviderError as exc:
                # The provider's own status (for example 400 INVALID_ARGUMENT) says what went wrong; never its text.
                status = {k: v for k, v in (("http_status", exc.http_status),
                                            ("provider_status", exc.provider_status)) if v is not None}
                self.trace.emit(conv_id, "model_response", "model", "failed", turn_id=turn, parent_id=request,
                                error_code=f"PROVIDER_{exc.code.upper()}", output=status or None,
                                duration_ms=int((time.perf_counter() - t0) * 1000))
                self._record_tool(conv_id, "model_call", "harness", {"error": exc.code, "attempt": attempt},
                                  ToolResult.fail("PROVIDER_" + exc.code.upper(), "The model call failed."))
                out_of_time = time.perf_counter() - turn_started + RETRY_DELAY_S + TIMEOUT_S > TURN_BUDGET_S
                if exc.code not in RETRYABLE_CODES or attempt == MAX_ATTEMPTS or out_of_time:
                    return exc
                self.sleep(RETRY_DELAY_S)
                continue
            self.trace.emit(conv_id, "model_response", "model", "completed", turn_id=turn, parent_id=request,
                            duration_ms=int((time.perf_counter() - t0) * 1000),
                            output={"tool_calls": [c.name for c in model_turn.tool_calls],
                                    "text": model_turn.text or ""})
            return model_turn
        raise AssertionError("unreachable: the last attempt returns")

    def _model_turn(self, conv: sqlite3.Row, turn: str) -> tuple[str | None, str | None]:
        """Runs the bounded tool loop. Returns (reply text or None, provider error code or None). No reply and no error
        means the model answered without usable text or ran out of steps."""
        conv_id = conv["id"]
        tools = BankingTools(self.conn, conv["snapshot_id"], conv["customer_id"], conv_id, clock=self.clock)
        turn_items: list[HistoryItem] = []
        history = self._history(conv_id)
        turn_started = time.perf_counter()
        for step in range(1, MAX_STEPS + 1):
            model_turn = self._generate(conv_id, turn, step, history + turn_items, turn_started)
            if isinstance(model_turn, ProviderError):
                return None, model_turn.code

            if model_turn.tool_calls:
                # All of a step's calls, in order, then all of their results (see HistoryItem): the provider sends
                # them back as one model turn and one result turn.
                results: list[HistoryItem] = []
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
                    results.append({"kind": "tool_result", "name": call.name, "result": result.model_dump(mode="json")})
                turn_items.extend(results)
                continue
            text = (model_turn.text or "").strip()
            return text or None, None
        return None, None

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
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",  # rowid breaks ties between equal timestamps
            (conv_id,),
        ).fetchone()

    def _pending_view(self, conv_id: str) -> dict[str, Any] | None:
        row = self._pending_row(conv_id)
        if row is None:
            return None
        snapshot_id = self._conversation(conv_id)["snapshot_id"]
        return {"action_id": row["id"], "action_type": row["action_type"],
                "amount": format_cents(row["amount_cents"]), "expires_at": row["expires_at"],
                # Shown in the approval panel: the same labels as the confirmation message, from the database.
                "source": self._account_label(snapshot_id, row["source_account_id"]),
                "target": self._target_label(snapshot_id, row)}

    def _next_seq(self, table: str, conv_id: str) -> int:
        row = self.conn.execute(f"SELECT COALESCE(MAX(seq), 0) + 1 FROM {table} WHERE conversation_id = ?",
                                (conv_id,)).fetchone()
        return int(row[0])

    def _append_message(self, conv_id: str, actor: str, content: str, origin: str | None = None) -> str:
        msg_id = f"MSG-{uuid.uuid4().hex[:10].upper()}"
        self.conn.execute(
            "INSERT INTO messages (id, conversation_id, seq, actor, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, conv_id, self._next_seq("messages", conv_id), actor, content, self.clock().isoformat()),
        )
        if actor == "agent1":
            output: dict[str, Any] = {"message_id": msg_id, "characters": len(content), "text": sanitize(content)}
            if origin:
                output["origin"] = origin  # text composed by the harness, not the model
            self.trace.emit(conv_id, "agent_message", "agent1", "completed", output=output)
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

    def _response(self, conv_id: str, calls_before: int) -> dict[str, Any]:
        last = self.conn.execute(
            "SELECT seq, actor, content, created_at FROM messages WHERE conversation_id = ? ORDER BY seq DESC LIMIT 1",
            (conv_id,),
        ).fetchone()
        tool_rows = self.conn.execute(
            "SELECT tool_name, origin, status, error_code FROM tool_calls WHERE conversation_id = ? AND seq > ? "
            "ORDER BY seq",
            (conv_id, calls_before),
        ).fetchall()
        return {
            "conversation_id": conv_id,
            "reply": dict(last),
            "pending_action": self._pending_view(conv_id),
            "tool_calls": [dict(r) for r in tool_rows],
        }
