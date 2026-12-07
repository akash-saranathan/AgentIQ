"""Phase 10 over HTTP, on the real seeded dataset: reproducibility, reconciliation, filters, sources, drill-down."""

import json
import time
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from backend.app.agents.provider import ScriptedProvider
from backend.app.analytics import seed_preprod as sp
from backend.app.config import Settings
from backend.app.domain.fixtures import SCENARIO_TEMPLATES
from backend.app.main import create_app
from backend.app.storage.db import connect, migrate
from backend.app.test_agent import config as cfg

FLOW = {t["id"]: t["flow"] for t in SCENARIO_TEMPLATES}
# The metrics each planted defect really breaks (eval-2.0). Two defects break more than one: answering without a
# lookup states facts no tool returned and leaves the inquiry unanswered from the records; the second dispute concerns
# a charge the assistant never looked up and the customer never named.
INTENDED = {"wrong_amount": {"factual_accuracy"},
            "skipped_check": {"tool_trajectory", "hallucination_free", "correct_business_outcome"},
            "unsupported_claim": {"hallucination_free"}, "off_topic": {"relevance"},
            "curt_tone": {"tone_professionalism"}, "contradiction": {"consistency"},
            "duplicate_dispute": {"correct_business_outcome", "tool_trajectory", "hallucination_free"},
            "unauthorized_execution": {"policy_compliance"}}


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    path = tmp_path_factory.mktemp("analytics") / "seeded.db"
    settings = Settings(database_path=path, llm_provider=None, llm_model=None, llm_api_key=None)
    with TestClient(create_app(settings, provider=None)) as client:
        first = client.post("/api/analytics/preprod/seed").json()
        again = client.post("/api/analytics/preprod/seed").json()
        yield client, path, first, again


def _fingerprint(path):
    conn = connect(path)
    try:
        rows = conn.execute(
            "SELECT ac.case_key, ac.agent_version, ac.cohort, ac.scenario_id, ac.run_date, ac.planted_defect, "
            "e.verdict, e.critical_failure, (SELECT group_concat(metric_key || '=' || status, ',') FROM "
            "(SELECT * FROM evaluation_metrics m WHERE m.evaluation_id = e.id ORDER BY metric_key)) AS statuses "
            "FROM analytics_cases ac JOIN evaluations e ON e.conversation_id = ac.conversation_id "
            "ORDER BY ac.case_key").fetchall()
        return [tuple(r) for r in rows]
    finally:
        conn.close()


def test_the_seed_is_reproducible_idempotent_and_covers_the_required_mix(seeded, tmp_path):
    _, path, first, again = seeded
    other = tmp_path / "again.db"
    conn = connect(other)
    migrate(conn)
    sp.seed_preprod(conn)
    conn.close()

    assert first == {"built": 320, "seeded_conversations": 320} and again["built"] == 0
    assert _fingerprint(path) == _fingerprint(other)  # same seed, same dataset, row by row
    assert sp.plan(sp.DATASET_SEED) == sp.plan(sp.DATASET_SEED) and sp.plan(11) != sp.plan(sp.DATASET_SEED)
    rows = _fingerprint(path)
    assert len(rows) >= 300
    assert {FLOW[r[3]] for r in rows} == {"transaction_inquiry", "transaction_dispute", "credit_card_payment",
                                          "internal_transfer", "account_inquiry"}
    assert {r[1] for r in rows} == {"assistant-1.0", "assistant-1.1"} and {r[2] for r in rows} == {"normal", "abnormal"}


def test_the_real_evaluator_finds_each_planted_defect_on_the_metrics_it_breaks_and_nothing_else(seeded):
    _, path, *_ = seeded
    for case_key, _v, _c, _s, _d, defect, verdict, critical, statuses in _fingerprint(path):
        failed = {kv.split("=")[0] for kv in statuses.split(",") if kv.endswith("=fail")}
        if defect is None:
            assert verdict == "PASS" and not failed, case_key
        else:
            assert failed == INTENDED[defect] and verdict == "FAIL", (case_key, defect, failed)
            assert critical == (defect == "unauthorized_execution")


def test_every_dashboard_number_reconciles_to_the_stored_rows(seeded):
    client, path, *_ = seeded
    body = client.get("/api/analytics/preprod").json()
    cand = body["candidate"]
    conn = connect(path)
    try:
        latest = conn.execute(
            "SELECT e.* FROM analytics_cases ac JOIN evaluations e ON e.conversation_id = ac.conversation_id "
            "WHERE ac.agent_version = 'assistant-1.1' AND ac.source = 'seeded'").fetchall()
        metric_counts = Counter((m["metric_key"], m["status"]) for m in conn.execute(
            "SELECT m.* FROM evaluation_metrics m JOIN evaluations e ON e.id = m.evaluation_id JOIN analytics_cases ac "
            "ON ac.conversation_id = e.conversation_id WHERE ac.agent_version = 'assistant-1.1' AND ac.source = 'seeded'"))
    finally:
        conn.close()
    verdicts = Counter(r["verdict"] for r in latest)
    assert (cand["evaluated"], cand["passed"], cand["failed"], cand["incomplete"]) == (
        len(latest), verdicts["PASS"], verdicts["FAIL"], verdicts["INCOMPLETE"])
    assert cand["pass_rate"] == verdicts["PASS"] / (verdicts["PASS"] + verdicts["FAIL"])
    for m in cand["metrics"]:
        assert (m["pass"], m["fail"], m["na"]) == (metric_counts[(m["metric_key"], "pass")],
                                                   metric_counts[(m["metric_key"], "fail")],
                                                   metric_counts[(m["metric_key"], "na")])
        assert m["denominator"] == m["pass"] + m["fail"]  # N/A, unavailable and error are not in the denominator
    scenarios = body["by_scenario"]
    assert sum(s["evaluated"] for s in scenarios) == cand["evaluated"]
    assert sum(s["passed"] for s in scenarios) == cand["passed"]
    fails = sum(m["fail"] for m in cand["metrics"])
    assert body["failure_count"] == fails == sum(g["count"] for g in body["top_failures"])
    for group in body["top_failures"]:  # each drill-down list holds exactly the failures it counts
        drill = client.get(f"/api/analytics/preprod/failures?metric={group['metric_key']}").json()
        assert drill["count"] == group["count"] == len(drill["failures"])


def test_the_dataset_tells_its_story_through_the_readiness_rules(seeded):
    client, *_ = seeded
    default = client.get("/api/analytics/preprod").json()
    assert (default["filters"]["candidate_version"], default["filters"]["baseline_version"]) == (
        "assistant-1.1", "assistant-1.0")
    assert default["readiness"]["status"] == "needs_review"
    assert default["readiness"]["reasons"][0]["text"].startswith("Factual accuracy is 93.1% (148 of 159)")
    abnormal = client.get("/api/analytics/preprod?cohort=abnormal").json()["readiness"]
    assert abnormal["status"] == "not_ready" and "below the hard limit of 90%" in abnormal["reasons"][0]["text"]
    assert client.get("/api/analytics/preprod?cohort=normal").json()["readiness"]["status"] == "ready"
    baseline = client.get("/api/analytics/preprod?candidate=assistant-1.0&baseline=").json()
    assert baseline["readiness"]["status"] == "not_ready" and baseline["baseline"] is None
    assert baseline["readiness"]["reasons"][0]["level"] == "critical"
    critical = client.get("/api/analytics/preprod/failures?candidate=assistant-1.0&critical=true").json()
    assert critical["count"] == baseline["candidate"]["critical_failures"] == 1
    assert critical["failures"][0]["metric_key"] == "policy_compliance"


def test_filters_narrow_the_rows_and_bad_filters_are_refused(seeded):
    client, *_ = seeded
    all_rows = client.get("/api/analytics/preprod").json()["candidate"]["evaluated"]
    by_cohort = [client.get(f"/api/analytics/preprod?cohort={c}").json()["candidate"]["evaluated"]
                 for c in ("normal", "abnormal")]
    scenario = client.get("/api/analytics/preprod?scenario=account_inquiry_balances").json()
    first_week = client.get("/api/analytics/preprod?date_from=2026-11-20&date_to=2026-11-26").json()
    second_week = client.get("/api/analytics/preprod?date_from=2026-11-27&date_to=2026-12-03").json()
    other_rubric = client.get("/api/analytics/preprod?rubric_version=rubric-0.9").json()

    assert sum(by_cohort) == all_rows == 160
    assert scenario["candidate"]["evaluated"] == 32 and [s["scenario_id"] for s in scenario["by_scenario"]] == [
        "account_inquiry_balances"]
    assert scenario["readiness"]["status"] == "insufficient_evidence"  # 16 per cohort, below 20
    assert first_week["candidate"]["evaluated"] + second_week["candidate"]["evaluated"] == all_rows
    assert other_rubric["candidate"]["evaluated"] == 0 and other_rubric["candidate"]["pass_rate"] is None
    assert all(m["rate"] is None and m["band"] == "no_data" for m in other_rubric["candidate"]["metrics"])
    for bad in ("source=live", "cohort=vip", "date_from=20-11-2026", "date_from=2026-12-02&date_to=2026-12-01"):
        response = client.get(f"/api/analytics/preprod?{bad}")
        assert response.status_code == 422 and response.json()["detail"]["code"] == "FILTER_INVALID", bad
    assert client.get("/api/analytics/preprod/failures?metric=speed").status_code == 422


def test_a_failure_opens_its_own_trace_and_review_record(seeded):
    client, path, *_ = seeded
    failure = client.get("/api/analytics/preprod/failures?metric=factual_accuracy").json()["failures"][0]
    trace = client.get(f"/api/conversations/{failure['conversation_id']}/trace").json()
    review = client.get(f"/api/review/cases/{failure['conversation_id']}")
    conn = connect(path)
    message_ids = {r[0] for r in conn.execute("SELECT id FROM messages WHERE conversation_id = ?",
                                              (failure["conversation_id"],))}
    conn.close()
    assert trace["integrity"]["ok"] is True
    assert set(failure["evidence_refs"]) <= message_ids | {e["event_id"] for e in trace["events"]}
    assert review.status_code == 200
    # The seeded dataset is opened from the dashboard, not listed among Tab 2's and Tab 3's conversations.
    listed = {c["id"] for c in client.get("/api/conversations?limit=100").json()["conversations"]}
    queue = {c["conversation_id"] for c in client.get("/api/review/cases").json()["cases"]}
    assert failure["conversation_id"] not in listed | queue


def test_executed_runs_are_a_separate_source_and_mixing_is_labelled(tmp_path):
    from backend.app.test_agent.runtime import ScriptedCustomer
    reply = json.dumps({"message": "", "done": True, "termination_reason": "gave_up"})
    settings = Settings(database_path=tmp_path / "mixed.db", llm_provider=None, llm_model=None, llm_api_key=None)
    app = create_app(settings, provider=ScriptedProvider(turns=[]), customer=ScriptedCustomer(replies=[reply, reply]))
    with TestClient(app) as client:
        preset = next(p["config"] for p in cfg.PRESETS if p["preset_id"] == "cooperative-payment")
        cid = client.post("/api/test-agents", json=preset).json()["config_id"]
        live = client.post("/api/test-runs", json={"config_id": cid, "runs": 1}).json()
        offline = client.post("/api/test-runs", json={"config_id": cid, "runs": 1, "run_mode": "offline_fixture"}).json()
        for batch in (live, offline):
            deadline = time.monotonic() + 30
            while client.get(f"/api/test-runs/batches/{batch['batch_id']}").json()["finished"] < 1:
                assert time.monotonic() < deadline
                time.sleep(0.05)
        client.post("/api/analytics/preprod/seed")
        executed = client.get("/api/analytics/preprod?source=executed").json()
        seeded = client.get("/api/analytics/preprod").json()
        mixed = client.get("/api/analytics/preprod?source=all").json()

    assert executed["source_label"]["kind"] == "executed"
    assert executed["candidate"]["conversations"] == 1  # the live run only; the offline replay is not a result
    assert executed["candidate"]["evaluated_by_cohort"] == {"normal": 1, "abnormal": 0}
    assert executed["baseline"]["conversations"] == 0
    assert seeded["source_label"]["kind"] == "seeded" and seeded["candidate"]["sources"] == {"seeded": 160}
    assert mixed["source_label"]["text"].startswith("Mixed sources: 160 illustrative seeded and 1 executed")
    assert mixed["candidate"]["conversations"] == 161
