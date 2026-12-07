from fastapi.testclient import TestClient

from backend.app.agents.provider import ModelTurn, ProviderError, ScriptedProvider, ToolCall
from backend.app.config import Settings
from backend.app.main import create_app

CHK, CARD = "ACC-1001-CHK", "CARD-1001"


def _settings(tmp_path):
    return Settings(database_path=tmp_path / "api.db", llm_provider=None, llm_model=None, llm_api_key=None)


def _client(tmp_path, provider=None):
    return TestClient(create_app(_settings(tmp_path), provider=provider))


def test_scenarios_are_listed_without_hidden_expectations(tmp_path):
    with _client(tmp_path) as client:
        body = client.get("/api/scenarios").json()
    assert len(body["scenarios"]) == 6
    assert all("expected" not in s for s in body["scenarios"])
    assert {s["flow_label"] for s in body["scenarios"]} >= {"Credit card payment", "Internal transfer"}


def test_creating_a_conversation_without_a_provider_is_refused_honestly(tmp_path):
    with _client(tmp_path) as client:
        response = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "PROVIDER_NOT_CONFIGURED"


def test_unknown_scenario_and_conversation_return_404(tmp_path):
    with _client(tmp_path, provider=ScriptedProvider()) as client:
        assert client.post("/api/conversations", json={"scenario_id": "nope"}).status_code == 404
        assert client.get("/api/conversations/CONV-MISSING").status_code == 404
        assert client.post("/api/conversations/CONV-MISSING/messages",
                           json={"content": "hi"}).status_code == 404


def test_extra_fields_and_empty_messages_are_rejected(tmp_path):
    with _client(tmp_path, provider=ScriptedProvider()) as client:
        conv = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()
        cid = conv["conversation_id"]
        assert client.post("/api/conversations", json={"scenario_id": "x", "owner": "other"}).status_code == 422
        assert client.post(f"/api/conversations/{cid}/messages", json={"content": ""}).status_code == 422


def test_full_payment_over_http_requires_a_real_customer_yes(tmp_path):
    provider = ScriptedProvider(turns=[
        ModelTurn(tool_calls=(ToolCall("prepare_payment", {"card_id": CARD, "from_account_id": CHK,
                                                           "amount": "75.00"}),)),
        ModelTurn(text="Pay $75.00 from Everyday Checking to your Rewards Card? Reply yes or no."),
    ])
    with _client(tmp_path, provider=provider) as client:
        conv = client.post("/api/conversations", json={"scenario_id": "card_payment_success"}).json()
        cid = conv["conversation_id"]
        assert conv["runtime_mode"] == "offline_fixture"
        proposal = client.post(f"/api/conversations/{cid}/messages",
                               json={"content": "Pay $75 on my card"}).json()
        assert proposal["pending_action"]["amount"] == "$75.00"
        done = client.post(f"/api/conversations/{cid}/messages", json={"content": "yes"}).json()
        assert done["reply"]["content"].startswith("Done. $75.00 was paid")
        view = client.get(f"/api/conversations/{cid}").json()
    assert [m["actor"] for m in view["messages"]][-1] == "agent1"
    assert view["pending_action"] is None


def test_provider_failure_is_a_fallback_not_a_500(tmp_path):
    provider = ScriptedProvider(turns=[ProviderError("unavailable")])
    with _client(tmp_path, provider=provider) as client:
        cid = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()[
            "conversation_id"]
        response = client.post(f"/api/conversations/{cid}/messages", json={"content": "balance?"})
    assert response.status_code == 200
    reply = response.json()["reply"]["content"]
    assert "technical problem" in reply and "rephrase" not in reply
