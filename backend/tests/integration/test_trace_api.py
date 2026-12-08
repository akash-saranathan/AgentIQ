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


def test_list_shows_the_latest_verdict_and_whether_it_used_the_current_logic(tmp_path):
    """Phase 15: the list says how each conversation scored, and flags a score from older evaluation logic."""
    from backend.app.storage.db import connect

    with _client(tmp_path, []) as client:
        cid = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()[
            "conversation_id"]
        before = client.get("/api/conversations").json()["conversations"][0]
        client.post(f"/api/conversations/{cid}/evaluate")
        after = client.get("/api/conversations").json()["conversations"][0]
        conn = connect(tmp_path / "trace-api.db")
        try:
            conn.execute("UPDATE evaluations SET evaluator_version = 'eval-1.0' WHERE conversation_id = ?", (cid,))
            conn.commit()
        finally:
            conn.close()
        older = client.get("/api/conversations").json()["conversations"][0]
    assert (before["verdict"], before["current_logic"]) == (None, None)
    assert after["verdict"] == "INCOMPLETE" and after["current_logic"] is True
    assert after["evaluator_version"] == "eval-2.0" and after["rubric_version"] == "rubric-2.0"
    assert older["current_logic"] is False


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


def test_chat_history_lists_only_banking_agent_chats_and_keeps_earlier_ones(tmp_path):
    """BUG-002: Tab 1's history. Test runs and seeded or imported cases are not chats; a new chat deletes nothing."""
    from backend.app.agents.banking_agent import Agent1Service
    from backend.app.storage.db import connect

    with _client(tmp_path, []) as client:
        first = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()
        second = client.post("/api/conversations", json={"scenario_id": "card_payment_success"}).json()
        # No scripted model turns: the reply is the technical fallback, but the customer's message is stored.
        client.post(f"/api/conversations/{first['conversation_id']}/messages", json={"content": "x" * 130})
        conn = connect(tmp_path / "trace-api.db")
        try:
            run = Agent1Service(conn, client.app.state.provider).start_conversation("card_payment_success", "preprod")
            seeded = Agent1Service(conn, client.app.state.provider).start_conversation("card_payment_success")
            conn.execute("UPDATE conversations SET fixture_label = 'seeded_illustrative: x' WHERE id = ?",
                         (seeded["conversation_id"],))
        finally:
            conn.close()
        chats = client.get("/api/conversations", params={"source": "chat"}).json()["conversations"]
        everything = client.get("/api/conversations").json()["conversations"]
        assert client.get("/api/conversations", params={"source": "other"}).status_code == 422
    assert [c["id"] for c in chats] == [second["conversation_id"], first["conversation_id"]]
    assert chats[0]["last_message_at"] and chats[0]["message_count"] == 1
    assert chats[0]["first_customer_message"] is None  # greeting only: never started
    assert chats[1]["first_customer_message"] == "x" * 120  # the preview is cut to 120 characters
    assert {run["conversation_id"], seeded["conversation_id"]} <= {c["id"] for c in everything}


def test_restoring_a_conversation_is_read_only_and_keeps_its_pending_approval(tmp_path):
    """BUG-002: Tab 1 restores by reading the conversation again; that must never repeat a message or a payment."""
    turns = [ModelTurn(tool_calls=(ToolCall("prepare_payment", {"card_id": "CARD-1001", "amount": "75.00",
                                                                "from_account_id": "ACC-1001-CHK"}),)),
             ModelTurn(text="I've prepared that for you.")]
    with _client(tmp_path, turns) as client:
        cid = client.post("/api/conversations", json={"scenario_id": "card_payment_success"}).json()["conversation_id"]
        client.post(f"/api/conversations/{cid}/messages", json={"content": "Pay $75 on my card from checking"})
        views = [client.get(f"/api/conversations/{cid}").json() for _ in range(3)]
        trace = client.get(f"/api/conversations/{cid}/trace").json()
    assert views[0] == views[1] == views[2]
    assert views[0]["status"] == "active" and views[0]["scenario_id"] == "card_payment_success"
    assert views[0]["pending_action"]["amount"] == "$75.00"
    assert views[0]["messages"][-1]["content"].startswith("Please confirm: pay $75.00")
    assert [m["actor"] for m in views[0]["messages"]].count("customer") == 1
    assert not any(e["tool_name"] == "execute_payment" for e in trace["events"])  # still waiting for a yes
