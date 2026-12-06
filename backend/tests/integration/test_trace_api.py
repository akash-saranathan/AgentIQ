from fastapi.testclient import TestClient

from backend.app.agents.provider import ModelTurn, ScriptedProvider, ToolCall
from backend.app.config import Settings
from backend.app.main import create_app


def _client(tmp_path, turns):
    settings = Settings(database_path=tmp_path / "trace-api.db", llm_provider=None, llm_model=None, llm_api_key=None)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=turns)))


def test_trace_endpoint_returns_ordered_events_and_counts(tmp_path):
    turns = [ModelTurn(tool_calls=(ToolCall("get_balance", {"account_id": "ACC-1001-CHK"}),)),
             ModelTurn(text="Your balance is $4,250.00.")]
    with _client(tmp_path, turns) as client:
        cid = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()[
            "conversation_id"]
        client.post(f"/api/conversations/{cid}/messages", json={"content": "balance?"})
        trace = client.get(f"/api/conversations/{cid}/trace").json()
    assert trace["integrity"]["ok"] is True
    # Provenance travels with the trace.
    assert trace["conversation"]["scenario_id"] == "account_inquiry_balances"
    assert trace["conversation"]["environment"] == "manual_demo"
    assert trace["conversation"]["runtime_mode"] in ("live_model", "offline_fixture")
    assert trace["conversation"]["status"] == "active"
    seqs = [e["seq"] for e in trace["events"]]
    assert seqs == sorted(seqs) and seqs[0] == 1
    assert trace["counts"]["tool_attempts"] == 1 and trace["counts"]["tool_successes"] == 1
    assert any(e["event_type"] == "tool_finished" and e["tool_name"] == "get_balance" for e in trace["events"])


def test_unknown_trace_returns_404_and_list_shows_conversations(tmp_path):
    with _client(tmp_path, []) as client:
        assert client.get("/api/conversations/CONV-NOPE/trace").status_code == 404
        cid = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()[
            "conversation_id"]
        listed = client.get("/api/conversations").json()["conversations"]
    assert [c["id"] for c in listed] == [cid]
    assert listed[0]["event_count"] >= 1
    assert listed[0]["environment"] == "manual_demo" and listed[0]["fixture_label"] is None
    assert "model_id" in listed[0]


def test_complete_then_message_and_complete_again_are_refused(tmp_path):
    with _client(tmp_path, [ModelTurn(text="Hi.")]) as client:
        cid = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()[
            "conversation_id"]
        done = client.post(f"/api/conversations/{cid}/complete")
        assert done.status_code == 200 and done.json()["status"] == "completed"
        assert client.post(f"/api/conversations/{cid}/complete").status_code == 409
        refused = client.post(f"/api/conversations/{cid}/messages", json={"content": "still there?"})
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "CONVERSATION_NOT_ACTIVE"
