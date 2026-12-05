from fastapi.testclient import TestClient

from backend.app.agents.provider import ModelTurn, ScriptedProvider, ToolCall
from backend.app.config import Settings
from backend.app.evaluation.rubric import JUDGE_KEYS
from backend.app.main import create_app


def _client(tmp_path, turns):
    settings = Settings(database_path=tmp_path / "eval-api.db", llm_provider=None, llm_model=None, llm_api_key=None)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=turns)))


def test_evaluate_without_a_judge_is_incomplete_and_every_metric_is_visible(tmp_path):
    turns = [ModelTurn(tool_calls=(ToolCall("get_balance", {"account_id": "ACC-1001-CHK"}),)),
             ModelTurn(text="Your checking balance is $4,250.00.")]
    with _client(tmp_path, turns) as client:
        cid = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()[
            "conversation_id"]
        client.post(f"/api/conversations/{cid}/messages", json={"content": "What is my checking balance?"})
        body = client.post(f"/api/conversations/{cid}/evaluate").json()
        listed = client.get(f"/api/conversations/{cid}/evaluations").json()["evaluations"]
        missing = client.post("/api/conversations/CONV-NOPE/evaluate")
        missing_list = client.get("/api/conversations/CONV-NOPE/evaluations")

    assert body["verdict"] == "INCOMPLETE" and body["judge_mode"] == "unavailable"
    assert len(body["metrics"]) == 8
    judged = [m["status"] for m in body["metrics"] if m["metric_key"] in JUDGE_KEYS]
    assert judged == ["unavailable"] * 4
    assert [e["version"] for e in listed] == [1]
    assert missing.status_code == 404 and missing_list.status_code == 404
