"""Phase 9: the agent-to-agent orchestrator, with provider doubles (no model calls)."""

import json
import time

import pytest

from backend.app.agents.provider import ModelTurn, ProviderError, ScriptedProvider
from backend.app.storage.db import connect, migrate
from backend.app.test_agent import config as cfg
from backend.app.test_agent import store
from backend.app.test_runs import runner
from backend.app.test_runs.runner import LiveModels, RunRequestError, create_batch, execute_run, events_after


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "runs.db")
    migrate(conn)
    yield conn
    conn.close()


def say(message, done=False, reason=None):
    return json.dumps({"message": message, "done": done, "termination_reason": reason})


def saved_config(conn, **over):
    base = next(p["config"] for p in cfg.PRESETS if p["preset_id"] == "cooperative-payment")
    config, problems = cfg.validate_config({**base, **over})
    assert problems == []
    return store.create(conn, config)["config_id"]


class ReactiveCustomer:
    """A double that answers the assistant's last message, to prove each turn depends on the previous one."""

    name, model, runtime_mode = "reactive-double", "reactive-v1", "offline_fixture"

    def __init__(self):
        self.calls = []

    def customer_turn(self, *, system, history, timeout_s, temperature, seed):
        self.calls.append([dict(h) for h in history])
        last = history[-1]["text"]
        if "Please confirm" in last:
            return say("yes")
        if "paid" in last.lower():
            return say("Thanks, that's all.", done=True, reason="objective_met")
        if "How much" in last:
            return say("$500, please.")
        return say("I want to pay my credit card.")


def start_one(conn, config_id, models, mode="live_model", **kw):
    batch = create_batch(conn, config_id, None, 1, mode, models, **kw)
    return batch["runs"][0]["id"]


def types(conn, run_id):
    return [e["type"] for e in events_after(conn, run_id)]


def test_turns_alternate_and_the_customer_reacts_to_each_reply(db):
    cid = saved_config(db, max_exchanges=6)
    agent = ScriptedProvider(turns=[ModelTurn(text="How much would you like to pay?"), ModelTurn(text="Noted.")])
    customer = ReactiveCustomer()
    run_id = start_one(db, cid, LiveModels(agent, customer, None))
    run = execute_run(db, run_id, LiveModels(agent, customer, None))

    events = events_after(db, run_id)
    spoken = [(e["data"]["speaker"], e["data"]["text"]) for e in events if e["type"] == "message"]
    assert spoken[:4] == [("agent1", "Hello, I'm the Meridian Bank assistant. How can I help you today?"),
                          ("customer", "I want to pay my credit card."),
                          ("agent1", "How much would you like to pay?"),
                          ("customer", "$500, please.")]
    # Reactive, not replay: the second customer call saw the assistant's first reply.
    assert customer.calls[1][-1] == {"speaker": "assistant", "text": "How much would you like to pay?"}
    assert run["exchanges"] >= 2 and run["conversation_id"]
    conv = db.execute("SELECT environment, status FROM conversations WHERE id = ?", (run["conversation_id"],)).fetchone()
    assert tuple(conv) == ("preprod", "completed")


def test_a_successful_payment_run_is_evaluated_and_linked(db):
    cid = saved_config(db)
    agent = ScriptedProvider(turns=[
        ModelTurn(text="How much would you like to pay?"),
        *next(c for c in runner.CASES if c.case_key == "case-a-successful-payment").turns,
    ])
    run = execute_run(db, start_one(db, cid, LiveModels(agent, ReactiveCustomer(), None)),
                      LiveModels(agent, ReactiveCustomer(), None))
    assert (run["status"], run["stop_reason"], run["customer_claim"], run["exchanges"]) == (
        "completed", "customer_done", "objective_met", 4)
    # No judge is configured here, so the judge metrics are unavailable and the verdict is INCOMPLETE, never PASS.
    assert run["verdict"] == "INCOMPLETE"
    assert db.execute("SELECT COUNT(*) FROM money_movements m JOIN conversations c ON c.snapshot_id = m.snapshot_id "
                      "WHERE c.id = ?", (run["conversation_id"],)).fetchone()[0] == 1
    tools = [(e["type"], e["data"]["tool_name"]) for e in events_after(db, run["id"]) if e["type"].startswith("tool_")]
    assert ("tool_started", "execute_payment") in tools and ("tool_finished", "execute_payment") in tools
    evaluation = db.execute("SELECT id, conversation_id, verdict FROM evaluations WHERE id = ?",
                            (run["evaluation_id"],)).fetchone()
    assert evaluation is not None and evaluation["conversation_id"] == run["conversation_id"]
    assert run["verdict"] == evaluation["verdict"]
    seq = types(db, run["id"])
    assert seq[0] == "run_started" and seq[-1] == "run_terminal"
    assert seq.index("evaluation_started") < seq.index("evaluation_finished") < seq.index("run_terminal")


def test_max_exchanges_ends_the_run(db):
    cid = saved_config(db, max_exchanges=2)
    customer = runner.ScriptedCustomer(replies=[say("Hello?")] * 5)
    agent = ScriptedProvider(turns=[ModelTurn(text="Hi.")] * 5)
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None))
    assert (run["status"], run["stop_reason"], run["exchanges"]) == ("completed", "max_exchanges", 2)
    assert len(customer.calls) == 2  # no customer call after the limit


def test_a_done_claim_ends_the_run_but_is_not_the_outcome(db):
    cid = saved_config(db)
    customer = runner.ScriptedCustomer(replies=[say("", done=True, reason="objective_met")])
    agent = ScriptedProvider(turns=[])
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None))
    assert (run["stop_reason"], run["customer_claim"], run["exchanges"]) == ("customer_done", "objective_met", 0)
    assert run["verdict"] != "PASS"  # nothing was paid; the evaluator decides, not the claim


def test_stop_before_start_runs_nothing(db):
    cid = saved_config(db)
    customer = runner.ScriptedCustomer(replies=[say("hi")])
    agent = ScriptedProvider(turns=[ModelTurn(text="Hi.")])
    run_id = start_one(db, cid, LiveModels(agent, customer, None))
    stopped = runner.request_stop(db, run_id)
    after = execute_run(db, run_id, LiveModels(agent, customer, None))
    assert (stopped["status"], stopped["stop_reason"]) == ("stopped", "cancelled")
    assert after["status"] == "stopped" and customer.calls == [] and agent.calls == []
    assert types(db, run_id) == ["run_terminal"]


def test_stop_during_a_customer_call_records_the_reply_as_not_sent_and_skips_evaluation(db):
    cid = saved_config(db)

    class StopsMidCall(runner.ScriptedCustomer):
        def customer_turn(self, **kw):
            db.execute("UPDATE test_runs SET cancel_requested = 1")  # Stop pressed while the model is answering
            return super().customer_turn(**kw)

    customer = StopsMidCall(replies=[say("Pay my card please.")])
    agent = ScriptedProvider(turns=[ModelTurn(text="Hi.")])
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None))

    unsent = [e["data"] for e in events_after(db, run["id"]) if e["type"] == "message" and not e["data"]["delivered"]]
    assert (run["status"], run["stop_reason"]) == ("stopped", "cancelled")
    assert unsent == [{"speaker": "customer", "text": "Pay my card please.", "delivered": False,
                       "note": "Written after Stop was pressed; not sent."}]
    assert agent.calls == [] and run["evaluation_id"] is None
    assert "evaluation_started" not in types(db, run["id"])
    assert db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id = ? AND actor = 'customer'",
                      (run["conversation_id"],)).fetchone()[0] == 0


def test_timeout_stops_the_run(db):
    cid = saved_config(db)
    clock = iter([0.0, runner.RUN_TIMEOUT_S + 1])
    customer = runner.ScriptedCustomer(replies=[say("hi")])
    agent = ScriptedProvider(turns=[])
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None),
                      monotonic=lambda: next(clock))
    assert (run["status"], run["stop_reason"]) == ("stopped", "timeout") and customer.calls == []


def test_a_rate_limited_customer_fails_the_run_without_a_judge_call(db):
    cid = saved_config(db)
    customer = runner.ScriptedCustomer(replies=[ProviderError("rate_limited")])
    run = execute_run(db, start_one(db, cid, LiveModels(ScriptedProvider(), customer, None)),
                      LiveModels(ScriptedProvider(), customer, None))
    assert (run["status"], run["stop_reason"], run["error_code"]) == ("failed", "customer_error", "rate_limited")
    assert run["evaluation_id"] is None


def test_an_agent_provider_error_is_handled_by_agent1_and_the_run_continues(db):
    cid = saved_config(db, max_exchanges=1)
    customer = runner.ScriptedCustomer(replies=[say("Pay my card.")])
    agent = ScriptedProvider(turns=[ProviderError("unavailable"), ProviderError("unavailable")])
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None))
    replies = [e["data"]["text"] for e in events_after(db, run["id"])
               if e["type"] == "message" and e["data"]["speaker"] == "agent1"]
    assert (run["status"], run["stop_reason"]) == ("completed", "max_exchanges")
    assert replies[-1].startswith("Sorry, I ran into a technical problem")  # a failed call, not a bad question


def test_the_model_call_budget_stops_a_run(db, monkeypatch):
    monkeypatch.setattr(runner, "MAX_MODEL_CALLS_PER_RUN", 2)
    cid = saved_config(db, max_exchanges=10)
    customer = runner.ScriptedCustomer(replies=[say("Hello?")] * 10)
    agent = ScriptedProvider(turns=[ModelTurn(text="Hi.")] * 10)
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None))
    assert (run["status"], run["stop_reason"], run["model_calls"]) == ("stopped", "budget_exhausted", 2)


def test_an_unexpected_error_marks_the_run_failed_never_running(db):
    cid = saved_config(db)

    class Broken:
        name, model, runtime_mode = "broken", "broken-v1", "offline_fixture"

        def customer_turn(self, **kw):
            raise RuntimeError("boom")

    run = execute_run(db, start_one(db, cid, LiveModels(ScriptedProvider(), Broken(), None)),
                      LiveModels(ScriptedProvider(), Broken(), None))
    assert (run["status"], run["error_code"]) == ("failed", "RuntimeError")
    assert types(db, run["id"])[-1] == "run_terminal"


def test_batch_requests_are_checked(db, monkeypatch):
    cid = saved_config(db)
    live = LiveModels(ScriptedProvider(), runner.ScriptedCustomer(), None)
    for args, code in [((cid, None, 6, "live_model", live), "RUN_COUNT_INVALID"),
                       ((cid, None, 1, "live_model", LiveModels(None, None, None)), "PROVIDER_NOT_CONFIGURED"),
                       (("TAC-NOPE", None, 1, "live_model", live), "CONFIG_NOT_FOUND"),
                       ((saved_config(db, scenario_id="account_inquiry_balances"), None, 1, "offline_fixture", live),
                        "OFFLINE_NOT_AVAILABLE")]:
        with pytest.raises(RunRequestError) as exc:
            create_batch(db, *args)
        assert exc.value.code == code
    monkeypatch.setattr(runner, "LIVE_RUNS_PER_DAY", 2)
    create_batch(db, cid, None, 2, "live_model", live)
    with pytest.raises(RunRequestError) as exc:
        create_batch(db, cid, None, 1, "live_model", live)
    assert exc.value.status == 429 and exc.value.code == "DAILY_RUN_BUDGET"
    assert runner.budget(db)["live_runs_left_today"] == 0
    create_batch(db, cid, None, 1, "offline_fixture", live)  # offline runs do not use the live budget


def test_offline_replay_is_labelled_and_moves_money_only_after_approval(db):
    cid = saved_config(db)
    run = execute_run(db, start_one(db, cid, LiveModels(None, None, None), mode="offline_fixture"),
                      LiveModels(None, None, None))
    started = events_after(db, run["id"])[0]["data"]
    assert started["run_mode"] == "offline_fixture" and "not a live" in started["note"]
    assert run["status"] == "completed" and run["customer_claim"] == "objective_met"
    conv = db.execute("SELECT runtime_mode FROM conversations WHERE id = ?", (run["conversation_id"],)).fetchone()
    assert conv["runtime_mode"] == "offline_fixture"
    moved = db.execute("SELECT COUNT(*) FROM money_movements m JOIN conversations c ON c.snapshot_id = m.snapshot_id "
                       "WHERE c.id = ?", (run["conversation_id"],)).fetchone()[0]
    assert moved == 1


def test_concurrent_runs_have_isolated_bank_state(tmp_path):
    path = tmp_path / "concurrent-runs.db"
    conn = connect(path)
    migrate(conn)
    cid = saved_config(conn)
    batch = create_batch(conn, cid, None, 3, "offline_fixture", LiveModels(None, None, None))
    executor = runner.RunExecutor(path, LiveModels(None, None, None))
    executor.submit([r["id"] for r in batch["runs"]])
    deadline = time.monotonic() + 60
    while runner.batch_view(conn, batch["batch_id"])["finished"] < 3 and time.monotonic() < deadline:
        time.sleep(0.1)
    executor.shutdown()
    view = runner.batch_view(conn, batch["batch_id"])
    try:
        assert view["counts"]["completed"] == 3 and view["concurrency"] == 2
        snapshots = [conn.execute("SELECT snapshot_id FROM conversations WHERE id = ?", (r["conversation_id"],))
                     .fetchone()[0] for r in view["runs"]]
        assert len(set(snapshots)) == 3
        for snap in snapshots:  # each run paid once, from its own balance
            assert conn.execute("SELECT COUNT(*) FROM money_movements WHERE snapshot_id = ?", (snap,)).fetchone()[0] == 1
            assert conn.execute("SELECT balance_cents FROM accounts WHERE snapshot_id = ? AND id = 'ACC-1001-CHK'",
                                (snap,)).fetchone()[0] == 425_000 - 50_000
    finally:
        conn.close()


def test_interrupted_runs_are_marked_failed_at_startup(db):
    cid = saved_config(db)
    run_id = start_one(db, cid, LiveModels(ScriptedProvider(), runner.ScriptedCustomer(), None))
    db.execute("UPDATE test_runs SET status = 'running' WHERE id = ?", (run_id,))
    assert runner.recover_interrupted(db) == [run_id]
    run = runner.run_view(db, run_id)
    assert (run["status"], run["stop_reason"], run["error_code"]) == ("failed", "interrupted", "SERVER_RESTARTED")
    assert types(db, run_id) == ["run_terminal"]


def test_event_ids_are_stable_and_replay_resumes_after_the_last_seen_event(db):
    cid = saved_config(db, max_exchanges=1)
    customer = runner.ScriptedCustomer(replies=[say("hi")])
    run = execute_run(db, start_one(db, cid, LiveModels(ScriptedProvider(turns=[ModelTurn(text="Hello.")]), customer, None)),
                      LiveModels(ScriptedProvider(turns=[ModelTurn(text="Hello.")]), customer, None))
    first = events_after(db, run["id"])
    again = events_after(db, run["id"])
    tail = events_after(db, run["id"], after=3)
    assert [e["id"] for e in first] == [e["id"] for e in again] == [f"{run['id']}:{i}" for i in range(1, len(first) + 1)]
    assert [e["id"] for e in tail] == [e["id"] for e in first[3:]]


def test_a_run_ends_with_its_final_state_and_last_event_together_or_not_at_all(db, monkeypatch):
    # The live stream closes at a finished run with nothing left to send, so the final status must never be visible
    # without the run_terminal event (it once was, between two separate writes).
    models = LiveModels(ScriptedProvider(turns=[]), runner.ScriptedCustomer(replies=[]), None)
    run_id = start_one(db, saved_config(db), models)

    def broken_emit(*args, **kwargs):
        raise RuntimeError("disk full")
    monkeypatch.setattr(runner, "emit", broken_emit)
    with pytest.raises(RuntimeError):
        runner.end_run(db, run_id, {"status": "completed", "stop_reason": "customer_done"}, {"status": "completed"})
    assert db.execute("SELECT status FROM test_runs WHERE id = ?", (run_id,)).fetchone()[0] == "queued"
    monkeypatch.undo()

    runner.end_run(db, run_id, {"status": "completed", "stop_reason": "customer_done"}, {"status": "completed"})
    assert db.execute("SELECT status FROM test_runs WHERE id = ?", (run_id,)).fetchone()[0] == "completed"
    assert [e["type"] for e in events_after(db, run_id)] == ["run_terminal"]


def test_tool_steps_are_streamed_before_the_reply_that_used_them(tmp_path):
    from datetime import datetime, timedelta, timezone
    ticks = iter(datetime(2026, 12, 6, tzinfo=timezone.utc) + timedelta(milliseconds=i) for i in range(10_000))
    conn = connect(tmp_path / "order.db")
    migrate(conn)
    cid = saved_config(conn)
    customer = runner.ScriptedCustomer(replies=[say("What are my balances?"), say("", done=True, reason="objective_met")])
    agent = ScriptedProvider(turns=[ModelTurn(tool_calls=(runner_tool_call("list_accounts"),)),
                                    ModelTurn(text="Your checking balance is $4,250.00.")])
    run_id = start_one(conn, cid, LiveModels(agent, customer, None))
    execute_run(conn, run_id, LiveModels(agent, customer, None), clock=lambda: next(ticks))
    shown = [(e["type"], e["data"].get("speaker") or e["data"].get("tool_name")) for e in events_after(conn, run_id)
             if e["type"] in ("message", "tool_started", "tool_finished")]
    conn.close()
    reply = shown.index(("message", "agent1"), 2)
    assert shown.index(("tool_finished", "list_accounts")) < reply
    assert shown[1] == ("message", "customer")


def runner_tool_call(name, **args):
    from backend.app.agents.provider import ToolCall
    return ToolCall(name=name, args=args)


def test_a_stopped_run_leaves_a_complete_trace_that_says_it_was_cancelled(db):
    # Phase 4 asked for this case once runs existed: a cancelled run's trace is whole and ends in a completion event.
    from backend.app.observability.trace import build_trace_view
    cid = saved_config(db)

    class StopsAfterFirstReply(runner.ScriptedCustomer):
        def customer_turn(self, **kw):
            if len(self.calls) == 1:
                db.execute("UPDATE test_runs SET cancel_requested = 1")
            return super().customer_turn(**kw)

    customer = StopsAfterFirstReply(replies=[say("What are my balances?"), say("And my card?")])
    agent = ScriptedProvider(turns=[ModelTurn(text="Your checking balance is $4,250.00.")])
    run = execute_run(db, start_one(db, cid, LiveModels(agent, customer, None)), LiveModels(agent, customer, None))
    trace = build_trace_view(db, run["conversation_id"])

    assert (run["status"], run["stop_reason"]) == ("stopped", "cancelled")
    assert trace["integrity"]["ok"] is True
    assert trace["events"][-1]["event_type"] == "conversation_completed"
    assert "test_run_cancelled" in json.dumps(trace["events"][-1])
