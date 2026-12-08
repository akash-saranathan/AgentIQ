from fastapi.testclient import TestClient

from backend.app.agents.provider import ScriptedProvider
from backend.app.config import Settings
from backend.app.evaluation.rubric import METRICS
from backend.app.main import create_app

METRIC_KEYS = [key for key, *_ in METRICS]


def _payload(base, comment="ok"):
    ratings = {k: {"result": "pass"} for k in METRIC_KEYS}
    return {"base_revision": base, "ratings": ratings, "error_labels": [], "severity": None,
            "expected_correction": None, "comment": comment}


def test_review_flow_over_http(tmp_path):
    settings = Settings(database_path=tmp_path / "review-api.db", llm_provider=None, llm_model=None, llm_api_key=None)
    with TestClient(create_app(settings, provider=ScriptedProvider(turns=[]))) as client:
        seeded = client.post("/api/review/seed").json()["created"]
        queue = client.get("/api/review/cases").json()
        cid = next(c["conversation_id"] for c in queue["cases"] if c["case_key"] == "case-a-successful-payment")
        detail = client.get(f"/api/review/cases/{cid}").json()
        saved = client.put(f"/api/review/cases/{cid}/draft", json=_payload(0)).json()
        stale = client.put(f"/api/review/cases/{cid}/draft", json=_payload(0))
        submitted = client.post(f"/api/review/cases/{cid}/submit", json={"base_revision": saved["revision"]})
        late = client.put(f"/api/review/cases/{cid}/draft", json=_payload(saved["revision"] + 1))
        unknown = client.get("/api/review/cases/CONV-NOPE")
        reveal_none = client.get(f"/api/review/cases/{cid}").json()
        reveal_some = client.get(f"/api/review/cases/{cid}?reveal=true").json()
        client.post(f"/api/conversations/{cid}/evaluate")
        revealed = client.get(f"/api/review/cases/{cid}?reveal=true").json()["automated"]

    assert len(seeded) == 3 and queue["counts"]["total"] == 3
    assert detail["ground_truth"]["is_failure_case"] is False  # reviewers see ground truth, never the agent
    assert saved["status"] == "draft" and saved["revision"] == 1
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "REVISION_CONFLICT"
    assert stale.json()["detail"]["current_revision"] == 1
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    assert late.status_code == 409 and late.json()["detail"]["code"] == "REVIEW_LOCKED"
    assert unknown.status_code == 404
    assert "automated" not in reveal_none  # default is independent review
    assert reveal_some["automated"] is None  # no evaluation has been run for this case yet
    # Once evaluated, each metric comes with its status, the judge's 1-5 score (null for rule checks) and the reason.
    assert {m["metric_key"] for m in revealed["metrics"]} == set(METRIC_KEYS)
    # Phase 15: with the method and evidence, and the logic that made it, for the side-by-side comparison.
    assert all(set(m) == {"metric_key", "status", "score", "reason", "method", "evidence_refs"}
               for m in revealed["metrics"])
    assert (revealed["evaluator_version"], revealed["rubric_version"], revealed["current_logic"]) == (
        "eval-2.0", "rubric-2.0", True)
    assert all(m["score"] is None for m in revealed["metrics"] if m["metric_key"] == "factual_accuracy")


def test_incomplete_submit_returns_problems_not_a_fake_success(tmp_path):
    settings = Settings(database_path=tmp_path / "review-api2.db", llm_provider=None, llm_model=None, llm_api_key=None)
    with TestClient(create_app(settings, provider=ScriptedProvider(turns=[]))) as client:
        client.post("/api/review/seed")
        cid = next(c["conversation_id"] for c in client.get("/api/review/cases").json()["cases"]
                   if c["case_key"] == "case-b-historical-unauthorized")
        client.put(f"/api/review/cases/{cid}/draft", json={"base_revision": 0, "ratings": {}})
        response = client.post(f"/api/review/cases/{cid}/submit", json={"base_revision": 1})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "REVIEW_INCOMPLETE"
    assert len(response.json()["detail"]["problems"]) >= len(METRIC_KEYS)
