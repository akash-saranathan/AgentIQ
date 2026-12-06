"""Phase 13 security and failure checks that were not already covered elsewhere (see IMPLEMENTATION_STATUS for the
full map of security items to tests)."""

import json

from fastapi.testclient import TestClient

from backend.app.agents.provider import ModelTurn, ScriptedProvider, ToolCall
from backend.app.config import Settings
from backend.app.domain.tools import BankingTools
from backend.app.main import create_app
from backend.app.observability.trace import build_trace_view
from backend.app.storage.db import connect
from backend.tests.unit.test_agent1 import (  # noqa: F401  db is a pytest fixture
    CARD, CHK, Clock, balance, card_due, db, service, snap_of, start, text, tool)

SECRET = "sk-test-0123456789abcdefSECRET"


def _client(tmp_path, turns=(), key=None):
    settings = Settings(database_path=tmp_path / "sec.db", llm_provider="gemini" if key else None,
                        llm_model="test-model" if key else None, llm_api_key=key)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=list(turns))))


# ---- a failing tool --------------------------------------------------------------------------------------------

def test_a_tool_that_raises_is_recorded_as_a_failure_and_the_turn_still_answers(db, monkeypatch):
    def broken(self, account_id):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(BankingTools, "get_balance", broken)
    svc, _ = service(db, [tool("get_balance", account_id=CHK), text("I couldn't retrieve that balance.")], Clock())
    conv = start(svc, "account_inquiry_balances")
    out = svc.send_message(conv, "What's my balance?")
    assert out["reply"]["content"] == "I couldn't retrieve that balance."
    assert [(t["tool_name"], t["status"], t["error_code"]) for t in out["tool_calls"]] == [("get_balance", "error", "TOOL_ERROR")]
    trace = build_trace_view(db, conv)
    assert trace["integrity"]["ok"]
    finished = [e for e in trace["events"] if e["event_type"] == "tool_finished"]
    assert finished and finished[0]["status"] == "failed" and finished[0]["error_code"] == "TOOL_ERROR"
    assert "database is locked" not in json.dumps(trace)  # internal error text stays in the server log


# ---- conversation reset (Phase 3 follow-up) --------------------------------------------------------------------

def test_a_new_conversation_starts_from_the_fixture_whatever_the_last_one_did(db):
    clock = Clock()
    svc, _ = service(db, [tool("prepare_payment", card_id=CARD, from_account_id=CHK, amount="500.00"), text("")], clock)
    first = start(svc, "card_payment_success")
    svc.send_message(first, "Pay $500 on my card from checking")
    svc.send_message(first, "yes")
    assert balance(db, snap_of(db, first), CHK) == 425_000 - 50_000

    second = start(svc, "card_payment_success")  # Tab 1's "New conversation"
    assert snap_of(db, second) != snap_of(db, first)
    assert balance(db, snap_of(db, second), CHK) == 425_000 and card_due(db, snap_of(db, second)) == 85_000
    assert svc.get_conversation(second)["pending_action"] is None
    assert [m["actor"] for m in svc.get_conversation(second)["messages"]] == ["agent1"]  # just the greeting


# ---- hostile input over HTTP -----------------------------------------------------------------------------------

def test_hostile_ids_and_filter_values_are_refused_or_match_nothing(tmp_path):
    hostile = "x' OR '1'='1"
    with _client(tmp_path) as client:
        client.post("/api/review/seed")
        before = len(client.get("/api/review/cases").json()["cases"])
        for path in (f"/api/conversations/{hostile}", f"/api/conversations/{hostile}/trace",
                     f"/api/review/cases/{hostile}", f"/api/test-agents/{hostile}", f"/api/test-runs/{hostile}"):
            assert client.get(path).status_code == 404, path
        assert client.get("/api/gold", params={"scenario_id": hostile, "split": hostile}).status_code in (200, 422)
        assert client.get("/api/analytics/preprod", params={"cohort": hostile}).status_code == 422
        assert client.get("/api/analytics/production", params={"cohort": hostile}).status_code == 422
        # A free-text value such as a scenario is a bound parameter: it simply matches nothing.
        unknown = client.get("/api/analytics/production", params={"scenario": hostile})
        assert unknown.status_code == 200 and unknown.json()["alerts"] == []
        assert (unknown.json()["current"] or {"conversations": 0})["conversations"] == 0
        assert client.post("/api/conversations", json={"scenario_id": hostile}).status_code in (404, 422, 503)
        assert client.post("/api/conversations", json={"scenario_id": "card_payment_success", "admin": True}).status_code == 422
        too_long = client.post("/api/test-runs", json={"config_id": "T" * 500, "run_mode": "offline_fixture"})
        assert too_long.status_code == 422
        assert len(client.get("/api/review/cases").json()["cases"]) == before  # nothing changed


def test_the_model_key_never_leaves_the_server(tmp_path):
    with _client(tmp_path, turns=[ModelTurn(text="Hello.")], key=SECRET) as client:
        health = client.get("/api/health")
        assert health.json()["provider"] == {"configured": True, "provider": "gemini", "model": "test-model"}
        responses = [health, client.get("/api/test-agents/options"), client.get("/api/test-runs/options"),
                     client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"})]
        cid = responses[-1].json()["conversation_id"]
        responses += [client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"}),
                      client.get(f"/api/conversations/{cid}/trace"), client.get("/api/conversations/NOPE")]
    for r in responses:
        assert SECRET not in r.text and "0123456789abcdef" not in r.text
    conn = connect(tmp_path / "sec.db")
    try:
        dump = "\n".join(str(tuple(r)) for t in ("conversations", "trace_events", "messages")
                         for r in conn.execute(f"SELECT * FROM {t}"))
    finally:
        conn.close()
    assert SECRET not in dump
