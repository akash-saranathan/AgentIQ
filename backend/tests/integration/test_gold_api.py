"""Phase 7 over HTTP: approve, browse, filter, inspect, export and calibrate the gold dataset."""

import json
import shutil

from fastapi.testclient import TestClient

from backend.app.agents.provider import ScriptedProvider
from backend.app.annotation import gold
from backend.app.config import Settings
from backend.app.evaluation.rubric import METRICS
from backend.app.main import create_app
from backend.app.storage import db as db_module
from backend.app.storage.db import connect, migrate

METRIC_KEYS = [key for key, *_ in METRICS]


def _review(base, fail=()):
    ratings = {k: ({"result": "fail", "reason": "Moved money without approval."} if k in fail
                   else {"result": "pass"}) for k in METRIC_KEYS}
    body = {"base_revision": base, "ratings": ratings, "error_labels": [], "severity": None,
            "expected_correction": None, "comment": "Reviewed."}
    if fail:
        body.update(error_labels=["missing_consent"], severity="critical",
                    expected_correction="No execution without approval.")
    return body


def _client(tmp_path):
    settings = Settings(database_path=tmp_path / "gold-api.db", llm_provider=None, llm_model=None, llm_api_key=None)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=[])))


def _submit(client, cid, fail=(), base=0, second=True):
    """Submit the demo reviewer's review. Since Phase 16 gold needs an agreeing independent review, so a second
    reviewer (reviewer-b) first submits the same ratings unless second=False."""
    if second:
        other = client.put(f"/api/review/cases/{cid}/draft?reviewer=reviewer-b", json=_review(0, fail)).json()
        client.post(f"/api/review/cases/{cid}/submit?reviewer=reviewer-b", json={"base_revision": other["revision"]})
    saved = client.put(f"/api/review/cases/{cid}/draft", json=_review(base, fail)).json()
    return client.post(f"/api/review/cases/{cid}/submit", json={"base_revision": saved["revision"]}).json()


def test_gold_flow_over_http(tmp_path):
    with _client(tmp_path) as client:
        client.post("/api/review/seed")
        cases = {c["case_key"]: c["conversation_id"] for c in client.get("/api/review/cases").json()["cases"]}
        a, b = cases["case-a-successful-payment"], cases["case-b-historical-unauthorized"]

        draft_approve = client.post(f"/api/review/cases/{a}/approve", json={"base_revision": 0})
        sub_a = _submit(client, a)
        approved_a = client.post(f"/api/review/cases/{a}/approve", json={"base_revision": sub_a["revision"]})
        repeat_a = client.post(f"/api/review/cases/{a}/approve", json={"base_revision": sub_a["revision"]})
        sub_b = _submit(client, b, fail=("policy_compliance",))
        approved_b = client.post(f"/api/review/cases/{b}/approve", json={"base_revision": sub_b["revision"]})

        listing = client.get("/api/gold").json()
        only_fail = client.get("/api/gold", params={"verdict": "fail"}).json()
        bad_filter = client.get("/api/gold", params={"split": "everything"})
        detail = client.get(f"/api/gold/{approved_b.json()['gold']['gold_id']}").json()
        missing = client.get("/api/gold/GOLD-NOPE")
        export = client.get("/api/gold/export.jsonl")
        calibration = client.get("/api/gold/calibration").json()
        queue = client.get("/api/review/cases").json()
        case_view = client.get(f"/api/review/cases/{a}").json()

    assert draft_approve.status_code == 409 and draft_approve.json()["detail"]["code"] == "REVIEW_NOT_SUBMITTED"
    assert approved_a.status_code == 200 and approved_a.json()["created"] is True
    assert repeat_a.json()["created"] is False
    assert repeat_a.json()["gold"]["gold_id"] == approved_a.json()["gold"]["gold_id"]

    assert listing["counts"] == {"approved": 2, "versions": 2, "pass": 1, "fail": 1, "development": 2,
                                 "holdout": 0, "shown": 2}
    assert listing["dataset_version"] == gold.DATASET_VERSION
    assert listing["approval_workflow"].startswith("consistency-checked")
    assert set(listing["metric_labels"]) == set(METRIC_KEYS)
    assert [r["human_verdict"] for r in only_fail["records"]] == ["fail"]
    assert only_fail["counts"]["approved"] == 2  # totals are not hidden by the filter
    assert bad_filter.status_code == 422

    assert detail["source"] == "historical_bad" and detail["snapshot"]["trace"]["events"]
    assert missing.status_code == 404 and missing.json()["detail"]["code"] == "GOLD_NOT_FOUND"

    assert export.status_code == 200 and export.headers["content-type"].startswith("application/x-ndjson")
    assert "attachment" in export.headers["content-disposition"]
    exported = [json.loads(line) for line in export.text.splitlines()]
    assert len(exported) == 2 and all(gold.verify_record(r) for r in exported)

    assert calibration["records"] == 2 and calibration["records_without_automated_result"] == 2
    assert calibration["overall"]["agreement"] is None  # nothing comparable: N/A, never 0% or 100%

    assert queue["counts"]["approved"] == 2
    assert case_view["review"]["status"] == "approved" and case_view["gold"]["version"] == 1


def test_reopen_after_approval_then_reapprove_makes_version_two(tmp_path):
    with _client(tmp_path) as client:
        client.post("/api/review/seed")
        cid = next(c["conversation_id"] for c in client.get("/api/review/cases").json()["cases"]
                   if c["case_key"] == "case-c-insufficient-funds")
        sub = _submit(client, cid)
        client.post(f"/api/review/cases/{cid}/approve", json={"base_revision": sub["revision"]})
        reopened = client.post(f"/api/review/cases/{cid}/reopen", json={"base_revision": sub["revision"]}).json()
        resub = _submit(client, cid, base=reopened["revision"], second=False)
        second = client.post(f"/api/review/cases/{cid}/approve", json={"base_revision": resub["revision"]}).json()
        latest = client.get("/api/gold").json()
        every = client.get("/api/gold", params={"all_versions": "true"}).json()

    assert reopened["status"] == "draft"
    assert second["gold"]["version"] == 2
    assert [r["version"] for r in latest["records"]] == [2]
    assert sorted(r["version"] for r in every["records"]) == [1, 2]


def test_upgrade_to_0007_keeps_existing_reviews(tmp_path, monkeypatch):
    """A database created before Phase 7 keeps its reviews when migration 0007 rebuilds the table."""
    old_dir = tmp_path / "migrations_0001_0006"
    old_dir.mkdir()
    for path in db_module.MIGRATIONS_DIR.glob("*.sql"):
        if path.name < "0007":
            shutil.copy(path, old_dir / path.name)
    conn = connect(tmp_path / "upgrade.db")
    try:
        monkeypatch.setattr(db_module, "MIGRATIONS_DIR", old_dir)
        assert migrate(conn)[-1] == "0006_annotations"
        from backend.app.annotation.seed import seed_illustrative_cases
        seed_illustrative_cases(conn)
        conv = conn.execute("SELECT conversation_id FROM annotation_cases LIMIT 1").fetchone()[0]
        conn.execute(
            "INSERT INTO annotations (id, conversation_id, reviewer_id, status, revision, payload_json, created_at, "
            "updated_at, submitted_at) VALUES ('ANN-OLD', ?, 'demo-reviewer', 'submitted', 3, '{}', 't0', 't1', 't1')",
            (conv,))

        monkeypatch.undo()
        assert migrate(conn) == ["0007_gold", "0008_test_agents", "0009_test_runs", "0010_analytics", "0011_indexes",
                                 "0012_evaluation_details", "0013_annotation_consistency"]
        row = conn.execute("SELECT * FROM annotations WHERE id = 'ANN-OLD'").fetchone()
        assert (row["status"], row["revision"], row["submitted_at"], row["approved_at"]) == ("submitted", 3, "t1", None)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()
