"""Agent-to-agent test runs: Agent 2 (test customer) talks to Agent 1 (the banking assistant).

How a run works:
- It uses the same Agent1Service as Tab 1, with its own isolated bank snapshot, in the 'preprod' environment.
- Agent 2 writes a customer message from the visible conversation; Agent 1 answers it, calling tools; repeat.
- The harness stops the run (customer done, exchange limit, Stop, timeout, budget or error) and the evaluator
  scores it. Agent 2's "done" is stored as a claim, never as the outcome.
- Every event the live view shows is stored first (test_run_events) and streamed from the database, so a
  reconnect or a page refresh replays exactly what happened.
- Stop: no model call starts after Stop is seen. A call already in flight is finished, its result is recorded
  and marked as not sent, and no evaluation is run (the judge would be another model call).
- Offline mode replays scripted messages for development. It is labelled and never presented as a live run.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.app.agents.banking_agent import GREETING, Agent1Service
from backend.app.agents.provider import ProviderError, ScriptedProvider
from backend.app.annotation.seed import CASES
from backend.app.domain.consent import utc_now
from backend.app.evaluation.engine import evaluate
from backend.app.storage.db import connect
from backend.app.test_agent import store as config_store
from backend.app.test_agent.config import MAX_RUNS, TestAgentConfig
from backend.app.test_agent.runtime import CustomerAgent, ScriptedCustomer, harness_stop
from backend.app.versions import AGENT_VERSION

MAX_CONCURRENCY = 2
RUN_TIMEOUT_S = 480.0
# Model calls one run may make (customer turns, including retries, plus Agent 1's model requests). The judge is
# not counted here; it runs once per evaluated run.
MAX_MODEL_CALLS_PER_RUN = 40
# Live runs allowed per UTC day, so a few clicks cannot use up the free-tier daily quota (D-071).
LIVE_RUNS_PER_DAY = 20

TERMINAL = ("completed", "stopped", "failed")

# Offline replay (development only): the scripted cases from the review seed, for the scenarios they cover.
OFFLINE_CASES = {c.scenario_id: c for c in CASES if not c.tamper_consent}


class RunRequestError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class RunNotFound(LookupError):
    pass


@dataclass
class LiveModels:
    """The live providers a run uses. Any of them may be None when no model is configured."""

    agent: Any
    customer: Any
    judge: Any

    @property
    def available(self) -> bool:
        return self.agent is not None and self.customer is not None


def offline_models(scenario_id: str) -> LiveModels:
    case = OFFLINE_CASES[scenario_id]
    replies = [json.dumps({"message": m, "done": False, "termination_reason": None}) for m in case.messages]
    replies.append(json.dumps({"message": "", "done": True, "termination_reason": "objective_met"}))
    return LiveModels(agent=ScriptedProvider(turns=list(case.turns)), customer=ScriptedCustomer(replies=replies),
                      judge=None)


# ---- creating runs --------------------------------------------------------------------------------------------

def _today_live_runs(conn: sqlite3.Connection, now: datetime) -> int:
    day = now.strftime("%Y-%m-%d")
    return conn.execute("SELECT COUNT(*) FROM test_runs WHERE run_mode = 'live_model' AND substr(created_at, 1, 10) = ?",
                        (day,)).fetchone()[0]


def budget(conn: sqlite3.Connection, clock: Callable[[], datetime] = utc_now) -> dict[str, int]:
    used = _today_live_runs(conn, clock())
    return {"live_runs_per_day": LIVE_RUNS_PER_DAY, "live_runs_used_today": used,
            "live_runs_left_today": max(0, LIVE_RUNS_PER_DAY - used), "max_runs_per_batch": MAX_RUNS,
            "max_concurrency": MAX_CONCURRENCY, "max_model_calls_per_run": MAX_MODEL_CALLS_PER_RUN,
            "run_timeout_s": int(RUN_TIMEOUT_S)}


def create_batch(conn: sqlite3.Connection, config_id: str, version: int | None, runs: int | None, run_mode: str,
                 live: LiveModels, clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    try:
        config, used_version = config_store.load_config(conn, config_id, version)
    except config_store.ConfigNotFound:
        raise RunRequestError(404, "CONFIG_NOT_FOUND", "No test customer configuration with that ID or version.") \
            from None
    count = config.runs if runs is None else runs
    if not 1 <= count <= MAX_RUNS:
        raise RunRequestError(422, "RUN_COUNT_INVALID", f"Choose between 1 and {MAX_RUNS} runs.")
    if run_mode == "live_model":
        if not live.available:
            raise RunRequestError(503, "PROVIDER_NOT_CONFIGURED", "The live model is not configured, so no live run "
                                  "can start. Add LLM_API_KEY to .env and restart the backend.")
        if _today_live_runs(conn, clock()) + count > LIVE_RUNS_PER_DAY:
            raise RunRequestError(429, "DAILY_RUN_BUDGET", f"This would pass today's limit of {LIVE_RUNS_PER_DAY} live "
                                  "runs. Try fewer runs or wait until tomorrow (UTC).")
    elif run_mode == "offline_fixture":
        if config.scenario_id not in OFFLINE_CASES:
            raise RunRequestError(422, "OFFLINE_NOT_AVAILABLE", "Offline replay exists only for the card payment "
                                  "scenarios. Use a live run for this scenario.")
    else:
        raise RunRequestError(422, "RUN_MODE_INVALID", "Run mode must be live_model or offline_fixture.")

    now = clock().isoformat()
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    run_ids = [f"RUN-{uuid.uuid4().hex[:10].upper()}" for _ in range(count)]
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("INSERT INTO test_batches (id, config_id, config_version, run_mode, requested_runs, concurrency, "
                     "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (batch_id, config_id, used_version, run_mode, count, min(count, MAX_CONCURRENCY), now))
        for position, run_id in enumerate(run_ids, start=1):
            conn.execute("INSERT INTO test_runs (id, batch_id, position, config_id, config_version, scenario_id, "
                         "run_mode, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?)",
                         (run_id, batch_id, position, config_id, used_version, config.scenario_id, run_mode, now))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return batch_view(conn, batch_id)


# ---- events ---------------------------------------------------------------------------------------------------

def emit(conn: sqlite3.Connection, run_id: str, event_type: str, data: dict[str, Any],
         clock: Callable[[], datetime] = utc_now) -> int:
    """Store one live-view event and return its sequence number. Only the run's own worker writes events."""
    conn.execute(
        "INSERT INTO test_run_events (run_id, seq, event_type, data_json, created_at) "
        "SELECT ?, COALESCE(MAX(seq), 0) + 1, ?, ?, ? FROM test_run_events WHERE run_id = ?",
        (run_id, event_type, json.dumps(data, sort_keys=True), clock().isoformat(), run_id))
    return conn.execute("SELECT MAX(seq) FROM test_run_events WHERE run_id = ?", (run_id,)).fetchone()[0]


def end_run(conn: sqlite3.Connection, run_id: str, fields: dict[str, Any], event: dict[str, Any],
            clock: Callable[[], datetime] = utc_now) -> None:
    """Set a run's final state and store its run_terminal event in one transaction, so a reader never sees a
    finished run without its last event (the live stream stops at a finished run with nothing left to send)."""
    assignments = ", ".join(f"{name} = ?" for name in fields)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(f"UPDATE test_runs SET {assignments} WHERE id = ?", (*fields.values(), run_id))
        emit(conn, run_id, "run_terminal", event, clock)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def events_after(conn: sqlite3.Connection, run_id: str, after: int = 0) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT seq, event_type, data_json, created_at FROM test_run_events WHERE run_id = ? "
                        "AND seq > ? ORDER BY seq", (run_id, after)).fetchall()
    return [{"id": f"{run_id}:{r['seq']}", "seq": r["seq"], "type": r["event_type"], "data": json.loads(r["data_json"]),
             "created_at": r["created_at"]} for r in rows]


# ---- reading --------------------------------------------------------------------------------------------------

def _run_row(conn: sqlite3.Connection, run_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM test_runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise RunNotFound(run_id)
    return row


def run_view(conn: sqlite3.Connection, run_id: str, with_events: bool = False) -> dict[str, Any]:
    r = _run_row(conn, run_id)
    view = {k: r[k] for k in r.keys() if k != "cancel_requested"}
    view["stop_requested"] = bool(r["cancel_requested"])
    view["run_ref"] = f"{r['config_id']}@v{r['config_version']}"
    if with_events:
        view["events"] = events_after(conn, run_id)
    return view


def batch_view(conn: sqlite3.Connection, batch_id: str) -> dict[str, Any]:
    b = conn.execute("SELECT * FROM test_batches WHERE id = ?", (batch_id,)).fetchone()
    if b is None:
        raise RunNotFound(batch_id)
    runs = [run_view(conn, r["id"]) for r in
            conn.execute("SELECT id FROM test_runs WHERE batch_id = ? ORDER BY position", (batch_id,)).fetchall()]
    counts = {s: sum(1 for r in runs if r["status"] == s) for s in ("queued", "running", *TERMINAL)}
    verdicts: dict[str, int] = {}
    for r in runs:
        if r["verdict"]:
            verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    # The name of the version that ran (a later rename does not relabel past batches).
    named = conn.execute("SELECT json_extract(config_json, '$.name') FROM test_agent_config_versions "
                         "WHERE config_id = ? AND version = ?", (b["config_id"], b["config_version"])).fetchone()
    return {"batch_id": b["id"], "config_id": b["config_id"], "config_version": b["config_version"],
            "config_name": named[0] if named else None,
            "run_ref": f"{b['config_id']}@v{b['config_version']}", "run_mode": b["run_mode"],
            "requested_runs": b["requested_runs"], "concurrency": b["concurrency"], "created_at": b["created_at"],
            "finished": sum(counts[s] for s in TERMINAL), "counts": counts, "verdicts": verdicts, "runs": runs}


def list_batches(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    ids = conn.execute("SELECT id FROM test_batches ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)).fetchall()
    return [batch_view(conn, r["id"]) for r in ids]


# ---- stopping -------------------------------------------------------------------------------------------------

def request_stop(conn: sqlite3.Connection, run_id: str, clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    """Ask a run to stop. A queued run is stopped at once; a running one stops at its next step."""
    row = _run_row(conn, run_id)
    if row["status"] in TERMINAL:
        return run_view(conn, run_id)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("UPDATE test_runs SET cancel_requested = 1 WHERE id = ?", (run_id,))
        stopped_now = conn.execute(
            "UPDATE test_runs SET status = 'stopped', stop_reason = 'cancelled', finished_at = ? "
            "WHERE id = ? AND status = 'queued'", (clock().isoformat(), run_id)).rowcount
        if stopped_now:
            emit(conn, run_id, "run_terminal", {"status": "stopped", "stop_reason": "cancelled", "exchanges": 0,
                                                "note": "Stopped before it started."}, clock)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return run_view(conn, run_id)


def stop_batch(conn: sqlite3.Connection, batch_id: str, clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    for r in conn.execute("SELECT id FROM test_runs WHERE batch_id = ?", (batch_id,)).fetchall():
        request_stop(conn, r["id"], clock)
    return batch_view(conn, batch_id)


def recover_interrupted(conn: sqlite3.Connection, clock: Callable[[], datetime] = utc_now) -> list[str]:
    """At startup, runs left queued or running by a previous process can no longer finish: say so plainly."""
    ids = [r["id"] for r in conn.execute("SELECT id FROM test_runs WHERE status IN ('queued', 'running')").fetchall()]
    for run_id in ids:
        end_run(conn, run_id, {"status": "failed", "stop_reason": "interrupted", "error_code": "SERVER_RESTARTED",
                               "finished_at": clock().isoformat()},
                {"status": "failed", "stop_reason": "interrupted",
                 "note": "The server restarted while this run was in progress."}, clock)
    return ids


# ---- one run --------------------------------------------------------------------------------------------------

class _RunState:
    def __init__(self) -> None:
        self.message_seq = 0
        self.trace_seq = 0
        self.customer_calls = 0


def _publish_new(conn: sqlite3.Connection, run_id: str, conv_id: str, st: _RunState, clock: Callable[[], datetime]) -> None:
    """Emit the conversation's new messages and tool steps from the stored records, in the order they happened:
    tool steps run before the reply that uses them. On equal timestamps, messages come first."""
    messages = conn.execute("SELECT id, seq, actor, content, created_at FROM messages WHERE conversation_id = ? "
                            "AND seq > ? ORDER BY seq", (conv_id, st.message_seq)).fetchall()
    trace = conn.execute("SELECT id, seq, event_type, tool_name, status, error_code, created_at FROM trace_events "
                         "WHERE conversation_id = ? AND seq > ? ORDER BY seq", (conv_id, st.trace_seq)).fetchall()
    items = [(m["created_at"], 0, m["seq"], m) for m in messages]
    items += [(e["created_at"], 1, e["seq"], e) for e in trace if e["event_type"] in ("tool_started", "tool_finished")]
    for _, kind, _, row in sorted(items, key=lambda item: item[:3]):
        if kind == 0:
            emit(conn, run_id, "message", {"speaker": "customer" if row["actor"] == "customer" else "agent1",
                                           "text": row["content"], "message_id": row["id"], "delivered": True}, clock)
        else:
            emit(conn, run_id, row["event_type"], {"tool_name": row["tool_name"], "status": row["status"],
                                                   "error_code": row["error_code"], "trace_event_id": row["id"]}, clock)
    if messages:
        st.message_seq = messages[-1]["seq"]
    if trace:
        st.trace_seq = trace[-1]["seq"]


def _transcript(conn: sqlite3.Connection, conv_id: str) -> list[dict[str, str]]:
    return [{"speaker": "customer" if m["actor"] == "customer" else "assistant", "text": m["content"]}
            for m in conn.execute("SELECT actor, content FROM messages WHERE conversation_id = ? "
                                  "AND actor IN ('customer', 'agent1') ORDER BY seq", (conv_id,)).fetchall()]


def _agent_calls(conn: sqlite3.Connection, conv_id: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM trace_events WHERE conversation_id = ? AND event_type = 'model_request'",
                        (conv_id,)).fetchone()[0]


def _stop_requested(conn: sqlite3.Connection, run_id: str) -> bool:
    return bool(conn.execute("SELECT cancel_requested FROM test_runs WHERE id = ?", (run_id,)).fetchone()[0])


def execute_run(conn: sqlite3.Connection, run_id: str, live: LiveModels,
                clock: Callable[[], datetime] = utc_now, monotonic: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    """Run one queued run to its end. Never leaves the run 'running': any unexpected error marks it failed."""
    claimed = conn.execute("UPDATE test_runs SET status = 'running', started_at = ? WHERE id = ? AND status = 'queued' "
                           "AND cancel_requested = 0", (clock().isoformat(), run_id)).rowcount
    if not claimed:
        return run_view(conn, run_id)  # stopped before it started, or already handled
    row = _run_row(conn, run_id)
    status, stop_reason, claim, error_code, conv_id = "failed", "error", None, None, None
    st = _RunState()
    started = monotonic()
    try:
        config, _ = config_store.load_config(conn, row["config_id"], row["config_version"])
        models = live if row["run_mode"] == "live_model" else offline_models(row["scenario_id"])
        emit(conn, run_id, "run_started", {
            "run_ref": f"{row['config_id']}@v{row['config_version']}", "config_name": config.name,
            "scenario_id": config.scenario_id, "persona": config.persona, "max_exchanges": config.max_exchanges,
            "run_mode": row["run_mode"],
            "customer_model": getattr(models.customer, "model", None), "agent_model": getattr(models.agent, "model", None),
            "note": None if row["run_mode"] == "live_model" else
            "Offline replay for development: scripted messages, not a live or reactive conversation."}, clock)
        service = Agent1Service(conn, models.agent, clock=clock)
        conv_id = service.start_conversation(config.scenario_id, environment="preprod")["conversation_id"]
        conn.execute("UPDATE test_runs SET conversation_id = ? WHERE id = ?", (conv_id, run_id))
        _publish_new(conn, run_id, conv_id, st, clock)
        status, stop_reason, claim, error_code = _converse(conn, run_id, row, config, models, service, conv_id, st,
                                                           started, clock, monotonic)
    except Exception as exc:  # unexpected: record it honestly rather than leave the run hanging
        status, stop_reason, error_code = "failed", "error", type(exc).__name__
    return _finish(conn, run_id, conv_id, status, stop_reason, claim, error_code, live if row["run_mode"] == "live_model"
                   else LiveModels(None, None, None), st, clock)


def _converse(conn: sqlite3.Connection, run_id: str, row: sqlite3.Row, config: TestAgentConfig, models: LiveModels,
              service: Agent1Service, conv_id: str, st: _RunState, started: float,
              clock: Callable[[], datetime], monotonic: Callable[[], float]) -> tuple[str, str, str | None, str | None]:
    exchanges = 0
    customer = CustomerAgent(models.customer, config)
    while True:
        if _stop_requested(conn, run_id):
            return "stopped", "cancelled", None, None
        if monotonic() - started > RUN_TIMEOUT_S:
            return "stopped", "timeout", None, None
        if st.customer_calls + _agent_calls(conn, conv_id) >= MAX_MODEL_CALLS_PER_RUN:
            return "stopped", "budget_exhausted", None, None

        emit(conn, run_id, "stage", {"stage": "customer", "label": "Test customer is writing"}, clock)
        try:
            result = customer.next_turn(_transcript(conn, conv_id))
        except ProviderError as exc:
            st.customer_calls += 1
            return "failed", "customer_error", None, exc.code
        st.customer_calls += result.attempts
        turn = result.turn
        decision = harness_stop(turn, exchanges, config.max_exchanges)

        if _stop_requested(conn, run_id):  # Stop arrived while the customer call was in flight
            if turn.message:
                emit(conn, run_id, "message", {"speaker": "customer", "text": turn.message, "delivered": False,
                                               "note": "Written after Stop was pressed; not sent."}, clock)
            return "stopped", "cancelled", None, None

        if decision.deliver_message:
            emit(conn, run_id, "stage", {"stage": "agent1", "label": "Banking assistant is replying"}, clock)
            service.send_message(conv_id, turn.message)
            exchanges += 1
            _publish_new(conn, run_id, conv_id, st, clock)
            conn.execute("UPDATE test_runs SET exchanges = ?, model_calls = ? WHERE id = ?",
                         (exchanges, st.customer_calls + _agent_calls(conn, conv_id), run_id))
        if decision.stop:
            return "completed", decision.reason or "customer_done", decision.customer_claim, None
        if exchanges >= config.max_exchanges:
            return "completed", "max_exchanges", None, None


def _register_for_analytics(conn: sqlite3.Connection, run_id: str, conv_id: str,
                            clock: Callable[[], datetime]) -> None:
    """A finished live run joins the "executed" source of the readiness dashboard. Offline replays do not: they
    are scripted development checks, not results. Cohort: a cooperative customer with no difficult behaviours is
    "normal", anything else "abnormal" (D-099)."""
    conn.execute(
        "INSERT OR IGNORE INTO analytics_cases (conversation_id, case_key, environment, source, dataset_version, "
        "agent_version, cohort, scenario_id, run_date, planted_defect, test_run_id, created_at) "
        "SELECT r.conversation_id, NULL, 'preprod', 'executed', NULL, ?, "
        "CASE WHEN v.persona = 'cooperative' AND json_array_length(json_extract(v.config_json, '$.behaviors')) = 0 "
        "THEN 'normal' ELSE 'abnormal' END, r.scenario_id, substr(r.created_at, 1, 10), NULL, r.id, ? "
        "FROM test_runs r JOIN test_agent_config_versions v ON v.config_id = r.config_id AND v.version = r.config_version "
        "WHERE r.id = ? AND r.run_mode = 'live_model' AND r.conversation_id = ?",
        (AGENT_VERSION, clock().isoformat(), run_id, conv_id))


def _finish(conn: sqlite3.Connection, run_id: str, conv_id: str | None, status: str, stop_reason: str,
            claim: str | None, error_code: str | None, models: LiveModels, st: _RunState,
            clock: Callable[[], datetime]) -> dict[str, Any]:
    evaluation_id = verdict = None
    if conv_id is not None:
        try:
            Agent1Service(conn, None, clock=clock).complete_conversation(conv_id, reason=f"test_run_{stop_reason}")
        except Exception:  # already completed: nothing to expire
            pass
        _publish_new(conn, run_id, conv_id, st, clock)
        # Stop means no further model calls, and a rate limit would only fail again, so those runs are not judged.
        # They can still be evaluated later from Trace & Evaluation.
        if stop_reason != "cancelled" and error_code != "rate_limited":
            emit(conn, run_id, "stage", {"stage": "evaluation", "label": "Evaluating the conversation"}, clock)
            emit(conn, run_id, "evaluation_started", {"conversation_id": conv_id}, clock)
            try:
                result = evaluate(conn, conv_id, models.judge, clock)
                evaluation_id, verdict = result["evaluation_id"], result["verdict"]
                emit(conn, run_id, "evaluation_finished", {
                    "evaluation_id": evaluation_id, "verdict": verdict, "critical_failure": result["critical_failure"],
                    "judge_mode": result["judge_mode"]}, clock)
            except Exception as exc:
                emit(conn, run_id, "evaluation_finished", {"evaluation_id": None, "verdict": None,
                                                           "error": type(exc).__name__}, clock)
    if conv_id is not None:
        _register_for_analytics(conn, run_id, conv_id, clock)
    calls = st.customer_calls + (_agent_calls(conn, conv_id) if conv_id else 0)
    exchanges = conn.execute("SELECT exchanges FROM test_runs WHERE id = ?", (run_id,)).fetchone()[0]
    end_run(conn, run_id, {"status": status, "stop_reason": stop_reason, "customer_claim": claim,
                           "error_code": error_code, "model_calls": calls, "evaluation_id": evaluation_id,
                           "verdict": verdict, "finished_at": clock().isoformat()},
            {"status": status, "stop_reason": stop_reason, "customer_claim": claim, "error_code": error_code,
             "exchanges": exchanges, "model_calls": calls, "conversation_id": conv_id,
             "evaluation_id": evaluation_id, "verdict": verdict}, clock)
    return run_view(conn, run_id)


# ---- executor -------------------------------------------------------------------------------------------------

class RunExecutor:
    """Runs queued runs in the background, at most MAX_CONCURRENCY at a time across all batches."""

    def __init__(self, database_path: Path, live: LiveModels) -> None:
        self.database_path = database_path
        self.live = live
        self._pool = ThreadPoolExecutor(max_workers=MAX_CONCURRENCY, thread_name_prefix="test-run")
        self._lock = threading.Lock()

    def submit(self, run_ids: list[str]) -> None:
        with self._lock:
            for run_id in run_ids:
                self._pool.submit(self._run, run_id)

    def _run(self, run_id: str) -> None:
        conn = connect(self.database_path)
        try:
            execute_run(conn, run_id, self.live)
        finally:
            conn.close()

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
