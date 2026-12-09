"""Phase 16 over HTTP: independent reviewers, the consistency check on submission, the gold gate (also against a
direct API call), resolution, configuration and the demonstration data. Offline: no model is configured."""

from fastapi.testclient import TestClient

from backend.app.agents.provider import ScriptedProvider
from backend.app.config import Settings
from backend.app.evaluation.rubric import METRICS
from backend.app.main import create_app

METRIC_KEYS = [k for k, *_ in METRICS]


def _client(tmp_path):
    settings = Settings(database_path=tmp_path / "consistency-api.db", llm_provider=None, llm_model=None,
                        llm_api_key=None)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=[])))


def _body(base, fail=()):
    ratings = {k: ({"result": "fail", "reason": "Needed more detail."} if k in fail else {"result": "pass"})
               for k in METRIC_KEYS}
    body = {"base_revision": base, "ratings": ratings, "error_labels": [], "severity": None,
            "expected_correction": None, "comment": "Reviewed."}
    if fail:
        body.update(error_labels=["other"], severity="minor", expected_correction="Add the detail.")
    return body


def _submit(client, cid, reviewer, fail=()):
    saved = client.put(f"/api/review/cases/{cid}/draft?reviewer={reviewer}", json=_body(0, fail)).json()
    return client.post(f"/api/review/cases/{cid}/submit?reviewer={reviewer}",
                       json={"base_revision": saved["revision"]}).json()


def test_two_reviewers_conflict_is_blocked_then_resolved_and_approved(tmp_path):
    with _client(tmp_path) as client:
        assert [r["reviewer_id"] for r in client.get("/api/review/reviewers").json()["reviewers"]][:3] == \
            ["reviewer-a", "reviewer-b", "reviewer-c"]
        client.post("/api/review/seed")
        cid = next(c["conversation_id"] for c in client.get("/api/review/cases").json()["cases"]
                   if c["case_key"] == "case-c-insufficient-funds")

        first = _submit(client, cid, "reviewer-a")
        assert first["consistency"]["metrics"]["factual_accuracy"]["status"] == "pending"
        # Reviewer B has not submitted, so A's ratings are hidden from B.
        hidden = client.get(f"/api/review/cases/{cid}?reviewer=reviewer-b").json()["other_reviews"]
        assert hidden["visible"] is False and hidden["count"] == 1 and hidden["reviews"] == []

        second = _submit(client, cid, "reviewer-b", fail=["factual_accuracy"])
        assert second["consistency"]["metrics"]["factual_accuracy"]["status"] == "inconsistent"
        assert second["consistency"]["eligible"] is False
        shown = client.get(f"/api/review/cases/{cid}?reviewer=reviewer-b").json()["other_reviews"]
        assert shown["visible"] and shown["reviews"][0]["reviewer_id"] == "reviewer-a"

        # A direct API call cannot skip the gate.
        blocked = client.post(f"/api/review/cases/{cid}/approve?reviewer=reviewer-a",
                              json={"base_revision": first["revision"]})
        assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "CONSISTENCY_BLOCKED"
        assert any("Factual accuracy" in p for p in blocked.json()["detail"]["problems"])
        assert client.get("/api/gold").json()["records"] == []

        overview = client.get("/api/consistency").json()
        assert overview["summary"]["inconsistent"] == 1 and overview["summary"]["consistent"] == 7
        assert overview["groups"][0]["status"] == "inconsistent"  # what needs attention comes first
        assert overview["summary"]["metric_comparisons"] == 8 and overview["model_available"] is False
        group_id = overview["groups"][0]["group_id"]
        detail = client.get(f"/api/consistency/groups/{group_id}").json()
        assert {m["reviewer_id"] for m in detail["members"]} == {"reviewer-a", "reviewer-b"}
        assert detail["conversations"][0]["messages"] and detail["revisions"]

        too_short = client.post(f"/api/consistency/groups/{group_id}/resolve",
                                json={"action": "reconcile", "reason": "ok", "resolved_by": "reviewer-c",
                                      "agreed_result": "pass"})
        assert too_short.status_code == 422
        resolved = client.post(f"/api/consistency/groups/{group_id}/resolve",
                               json={"action": "reconcile", "reason": "The refusal was stated correctly.",
                                     "resolved_by": "reviewer-c", "agreed_result": "pass"})
        assert resolved.status_code == 200 and resolved.json()["resolution"]["outcome"] == "resolved"
        again = client.post(f"/api/consistency/groups/{group_id}/resolve",
                            json={"action": "reconcile", "reason": "Second time.", "resolved_by": "reviewer-c",
                                  "agreed_result": "pass"})
        assert again.status_code == 409 and again.json()["detail"]["code"] == "NOT_RESOLVABLE"

        approved = client.post(f"/api/review/cases/{cid}/approve?reviewer=reviewer-a",
                               json={"base_revision": first["revision"]})
        assert approved.status_code == 200
        record = client.get(f"/api/gold/{approved.json()['gold']['gold_id']}").json()
        block = record["snapshot"]["annotation_consistency"]
        assert block["eligible"] and any(g["resolutions"] for g in block["groups"])
        assert record["approved_by"] == "reviewer-a"


def test_configuration_is_versioned_and_validated(tmp_path):
    with _client(tmp_path) as client:
        initial = client.get("/api/consistency/config").json()
        assert initial["version"] == 1 and initial["config"]["consistency_threshold"] == 100
        assert set(initial["help"]) == set(initial["config"])
        saved = client.put("/api/consistency/config",
                           json={**initial["config"], "similarity_threshold": 0.9, "saved_by": "reviewer-a"})
        assert saved.status_code == 200 and saved.json()["version"] == 2 and saved.json()["saved_by"] == "reviewer-a"
        neither = client.put("/api/consistency/config", json={**initial["config"], "exact_enabled": False,
                                                              "semantic_enabled": False, "saved_by": "reviewer-a"})
        assert neither.status_code == 422
        unknown = client.put("/api/consistency/config", json={**initial["config"], "metrics": ["made_up"],
                                                              "saved_by": "reviewer-a"})
        assert unknown.status_code == 422


def test_demonstration_data_runs_through_the_real_pipeline(tmp_path):
    with _client(tmp_path) as client:
        seeded = client.post("/api/consistency/seed").json()
        assert len(seeded["created"]) == 6 and seeded["run"]["model_calls"] == 0
        assert client.post("/api/consistency/seed").json()["created"] == []  # safe to repeat
        body = client.get("/api/consistency").json()
        by_type = {g["comparison_type"] for g in body["groups"]}
        assert by_type == {"same_conversation", "similar_conversations"}
        # Without a model the similar-conversation groups say so; nothing is guessed.
        assert {g["status"] for g in body["groups"] if g["comparison_type"] == "similar_conversations"} == {"unavailable"}
        only = client.get("/api/consistency", params={"status": "inconsistent"}).json()["groups"]
        assert [g["metric_key"] for g in only] == ["factual_accuracy"]
        assert client.get("/api/consistency/groups/CG-NOPE").status_code == 404
