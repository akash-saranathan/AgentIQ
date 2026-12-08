"""Phase 7: gold dataset. Approval, immutability, versions, splits, export and calibration math."""

import json
import sqlite3

import pytest

from backend.app.agents.banking_agent import Agent1Service
from backend.app.agents.provider import ModelTurn, ScriptedProvider, ToolCall
from backend.app.annotation import gold, service
from backend.app.annotation.seed import seed_illustrative_cases
from backend.app.domain.fixtures import FIXTURE_CLOCK
from backend.app.evaluation.engine import evaluate
from backend.app.evaluation.rubric import METRICS
from backend.app.storage.db import connect, migrate
from backend.app.versions import POLICY_VERSION

METRIC_KEYS = [key for key, *_ in METRICS]


def clock():
    return FIXTURE_CLOCK


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "gold.db")
    migrate(conn)
    seed_illustrative_cases(conn)
    yield conn
    conn.close()


def case_id(db, key):
    return db.execute("SELECT conversation_id FROM annotation_cases WHERE case_key = ?", (key,)).fetchone()[0]


CASE_A, CASE_B, CASE_C = "case-a-successful-payment", "case-b-historical-unauthorized", "case-c-insufficient-funds"


def ratings(fail=()):
    return {k: ({"result": "fail", "score": None, "reason": "Money moved without approval."} if k in fail
                else {"result": "pass", "score": None, "reason": None}) for k in METRIC_KEYS}


def payload(fail=(), comment="Checked against the trace."):
    p = {"ratings": ratings(fail), "error_labels": [], "severity": None, "expected_correction": None,
         "comment": comment}
    if fail:
        p.update(error_labels=["missing_consent"], severity="critical",
                 expected_correction="Do not execute without a valid customer approval.")
    return p


def submit_review(db, conv, fail=(), comment="Checked against the trace."):
    """The demo reviewer's review, plus an agreeing independent review by a second reviewer: since Phase 16 a review
    only reaches gold once another reviewer agrees (the annotation consistency gate)."""
    second = service.get_case(db, conv, "reviewer-b")["review"]
    if second["status"] in ("submitted", "approved"):
        second = service.reopen(db, conv, second["revision"], clock=clock, reviewer="reviewer-b")
    saved = service.save_draft(db, conv, second["revision"], payload(fail, "Independent check."), clock=clock,
                               reviewer="reviewer-b")
    service.submit(db, conv, saved["revision"], clock=clock, reviewer="reviewer-b")
    current = service.get_case(db, conv)["review"]["revision"]
    saved = service.save_draft(db, conv, current, payload(fail, comment), clock=clock)
    return service.submit(db, conv, saved["revision"], clock=clock)


def gold_count(db):
    return db.execute("SELECT COUNT(*) FROM gold_records").fetchone()[0]


# ---- approval ---------------------------------------------------------------------------------

def test_approval_creates_exactly_one_record_and_marks_the_review_approved(db):
    conv = case_id(db, CASE_A)
    submitted = submit_review(db, conv)
    out = gold.approve(db, conv, submitted["revision"], clock=clock)
    assert out["created"] is True
    assert out["review"]["status"] == "approved" and out["review"]["approved_at"]
    assert out["gold"]["version"] == 1 and out["gold"]["human_verdict"] == "pass"
    assert gold_count(db) == 1
    assert service.list_cases(db)["counts"]["approved"] == 1


def test_gold_cites_the_prompt_the_conversation_ran_with(db):
    from backend.app.versions import PROMPT_VERSION
    conv = case_id(db, CASE_A)
    started = json.loads(db.execute("SELECT output_json FROM trace_events WHERE conversation_id = ? "
                                    "AND event_type = 'conversation_started'", (conv,)).fetchone()[0])
    assert started["prompt_version"] == PROMPT_VERSION
    record = gold.approve(db, conv, submit_review(db, conv)["revision"], clock=clock)["gold"]
    assert gold.get_gold(db, record["gold_id"])["snapshot"]["versions"]["agent"]["prompt_version"] == PROMPT_VERSION

    # A conversation from before prompt-1.1 recorded no prompt version: it ran with prompt-1.0, the only one then.
    old = case_id(db, CASE_B)
    db.execute("UPDATE trace_events SET output_json = json_remove(output_json, '$.prompt_version') "
               "WHERE conversation_id = ? AND event_type = 'conversation_started'", (old,))
    record = gold.approve(db, old, submit_review(db, old)["revision"], clock=clock)["gold"]
    assert gold.get_gold(db, record["gold_id"])["snapshot"]["versions"]["agent"]["prompt_version"] == "prompt-1.0"


def test_repeated_approval_is_idempotent(db):
    conv = case_id(db, CASE_A)
    submitted = submit_review(db, conv)
    first = gold.approve(db, conv, submitted["revision"], clock=clock)
    again = gold.approve(db, conv, submitted["revision"], clock=clock)
    assert again["created"] is False
    assert again["gold"]["gold_id"] == first["gold"]["gold_id"]
    assert gold_count(db) == 1


def test_drafts_and_unstarted_reviews_cannot_become_gold(db):
    conv = case_id(db, CASE_A)
    with pytest.raises(gold.ReviewNotSubmitted):
        gold.approve(db, conv, 0, clock=clock)  # never reviewed
    saved = service.save_draft(db, conv, 0, payload(), clock=clock)
    with pytest.raises(gold.ReviewNotSubmitted):
        gold.approve(db, conv, saved["revision"], clock=clock)
    assert gold_count(db) == 0
    assert gold.list_gold(db)["records"] == []


def test_stale_revision_is_refused(db):
    conv = case_id(db, CASE_A)
    submitted = submit_review(db, conv)
    with pytest.raises(service.RevisionConflict):
        gold.approve(db, conv, submitted["revision"] - 1, clock=clock)
    assert gold_count(db) == 0


def test_approval_is_transactional(db, monkeypatch):
    conv = case_id(db, CASE_A)
    submitted = submit_review(db, conv)

    def fail(*_args, **_kwargs):
        raise RuntimeError("simulated failure after the gold insert")

    monkeypatch.setattr(gold, "_mark_approved", fail)
    with pytest.raises(RuntimeError):
        gold.approve(db, conv, submitted["revision"], clock=clock)
    assert gold_count(db) == 0  # the insert was rolled back with the failed status change
    assert service.get_case(db, conv)["review"]["status"] == "submitted"


def test_approved_review_is_locked(db):
    conv = case_id(db, CASE_A)
    submitted = submit_review(db, conv)
    gold.approve(db, conv, submitted["revision"], clock=clock)
    with pytest.raises(service.ReviewLocked):
        service.save_draft(db, conv, submitted["revision"], payload(), clock=clock)
    with pytest.raises(service.ReviewLocked):
        service.submit(db, conv, submitted["revision"], clock=clock)


# ---- what a gold record holds -------------------------------------------------------------------

def test_failed_conversation_is_kept_as_gold_with_full_evidence(db):
    conv = case_id(db, CASE_B)
    submitted = submit_review(db, conv, fail=("policy_compliance", "correct_business_outcome"))
    gold_id = gold.approve(db, conv, submitted["revision"], clock=clock)["gold"]["gold_id"]
    record = gold.get_gold(db, gold_id)
    snap = record["snapshot"]

    assert record["human_verdict"] == "fail" and record["severity"] == "critical"
    assert record["source"] == "historical_bad"
    assert [m["content"] for m in snap["messages"]] == [m["content"] for m in service.get_case(db, conv)["messages"]]
    assert snap["trace"]["events"] and snap["trace"]["integrity"]["ok"]
    assert snap["initial_state"]["accounts_cents"]["ACC-1001-CHK"] == 425_000
    assert snap["final_state"]["accounts_cents"]["ACC-1001-CHK"] == 375_000  # the flawed payment really moved money
    assert snap["final_state"]["money_movements"] == 1
    assert snap["expected_behavior"]["ground_truth"]["is_failure_case"] is True
    assert snap["human_review"]["error_labels"] == ["missing_consent"]
    assert snap["human_review"]["comment"] == "Checked against the trace."
    assert snap["versions"]["policy_version"] == POLICY_VERSION
    assert snap["versions"]["rubric_version"] and snap["versions"]["agent"]["model_id"]
    assert snap["provenance"]["approval_workflow"].startswith("consistency-checked")
    assert gold.verify_record(record)
    assert gold.list_gold(db, verdict="fail")["records"][0]["gold_id"] == gold_id


def test_gold_records_cannot_be_changed_or_deleted(db):
    conv = case_id(db, CASE_A)
    submitted = submit_review(db, conv)
    gold_id = gold.approve(db, conv, submitted["revision"], clock=clock)["gold"]["gold_id"]
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        db.execute("UPDATE gold_records SET human_verdict = 'fail' WHERE id = ?", (gold_id,))
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        db.execute("DELETE FROM gold_records WHERE id = ?", (gold_id,))
    assert gold.get_gold(db, gold_id)["human_verdict"] == "pass"


def test_a_revised_review_creates_a_new_version_and_keeps_the_old_one(db):
    conv = case_id(db, CASE_A)
    first = gold.approve(db, conv, submit_review(db, conv)["revision"], clock=clock)["gold"]
    reopened = service.reopen(db, conv, service.get_case(db, conv)["review"]["revision"], clock=clock)
    assert reopened["status"] == "draft"
    second = gold.approve(db, conv, submit_review(db, conv, comment="Second look: tone was fine.")["revision"],
                          clock=clock)["gold"]

    assert (first["version"], second["version"]) == (1, 2)
    assert second["gold_id"] != first["gold_id"]
    old = gold.get_gold(db, first["gold_id"])
    assert old["snapshot"]["human_review"]["comment"] == "Checked against the trace."
    assert old["snapshot_hash"] == first["snapshot_hash"] and gold.verify_record(old)
    assert [v["version"] for v in old["other_versions"]] == [2]
    latest = gold.list_gold(db)
    assert [r["version"] for r in latest["records"]] == [2]  # latest version by default
    assert latest["counts"]["approved"] == 1 and latest["counts"]["versions"] == 2
    assert sorted(r["version"] for r in gold.list_gold(db, latest_only=False)["records"]) == [1, 2]


def test_case_view_shows_the_latest_gold_version(db):
    conv = case_id(db, CASE_A)
    assert service.get_case(db, conv)["gold"] is None
    gold.approve(db, conv, submit_review(db, conv)["revision"], clock=clock)
    view = service.get_case(db, conv)["gold"]
    assert view["version"] == 1 and view["versions"] == 1
    assert next(c for c in service.list_cases(db)["cases"] if c["conversation_id"] == conv)["gold_versions"] == 1


# ---- splits ------------------------------------------------------------------------------------

def _completed_run(db, scenario, turns, messages):
    svc = Agent1Service(db, ScriptedProvider(turns=list(turns)), clock=clock, sleep=lambda _s: None)
    conv = svc.start_conversation(scenario)["conversation_id"]
    for text in messages:
        svc.send_message(conv, text)
    svc.complete_conversation(conv)
    return conv


def test_split_follows_scenario_family_and_never_leaks(db):
    transfer = _completed_run(db, "internal_transfer_success",
                              [ModelTurn(text="Which accounts should I use?")], ["I want to move money"])
    for conv in (case_id(db, CASE_A), transfer):
        gold.approve(db, conv, submit_review(db, conv)["revision"], clock=clock)
    # A second version of the transfer stays in the same split.
    service.reopen(db, transfer, service.get_case(db, transfer)["review"]["revision"], clock=clock)
    gold.approve(db, transfer, submit_review(db, transfer)["revision"], clock=clock)

    rows = db.execute("SELECT conversation_id, scenario_family, split FROM gold_records").fetchall()
    assert {(r["scenario_family"], r["split"]) for r in rows} == {
        ("credit_card_payment", "development"), ("internal_transfer", "holdout")}
    for conv in {r["conversation_id"] for r in rows}:
        assert len({r["split"] for r in rows if r["conversation_id"] == conv}) == 1  # no conversation in both
    counts = gold.list_gold(db)["counts"]
    assert (counts["development"], counts["holdout"]) == (1, 1)
    assert [r["split"] for r in gold.list_gold(db, split="holdout")["records"]] == ["holdout"]


# ---- export ------------------------------------------------------------------------------------

def test_export_round_trip_and_tamper_check(db):
    for key, fail in ((CASE_A, ()), (CASE_B, ("policy_compliance",))):
        conv = case_id(db, key)
        gold.approve(db, conv, submit_review(db, conv, fail=fail)["revision"], clock=clock)

    lines = gold.export_jsonl(db).splitlines()
    records = [json.loads(line) for line in lines]
    assert len(records) == 2
    required = {"gold_id", "conversation_id", "version", "dataset_version", "split", "human_verdict", "source",
                "snapshot_hash", "approved_at", "snapshot"}
    assert all(required <= set(r) for r in records)
    assert all(gold.verify_record(r) for r in records)
    by_id = {r["gold_id"]: r for r in records}
    for gold_id, record in by_id.items():
        stored = gold.get_gold(db, gold_id)
        assert record["snapshot"] == stored["snapshot"]  # the export carries the exact stored snapshot
        assert record["snapshot_hash"] == stored["snapshot_hash"]

    tampered = dict(records[0], snapshot=dict(records[0]["snapshot"], messages=[]))
    assert not gold.verify_record(tampered)
    only_fail = [json.loads(line) for line in gold.export_jsonl(db, verdict="fail").splitlines()]
    assert [r["human_verdict"] for r in only_fail] == ["fail"]
    assert gold.export_jsonl(db, split="holdout") == ""


# ---- calibration -------------------------------------------------------------------------------

def _snap(human, auto):
    """human/auto: {metric: result}. auto=None means no automated evaluation at approval."""
    return {"human_review": {"ratings": {k: {"result": v} for k, v in human.items()}},
            "automated_reference": None if auto is None else {"metrics": auto}}


def test_calibration_math_with_known_counts():
    snaps = [
        _snap({"policy_compliance": "fail", "factual_accuracy": "pass"}, {"policy_compliance": "fail", "factual_accuracy": "pass"}),
        _snap({"policy_compliance": "fail", "factual_accuracy": "pass"}, {"policy_compliance": "pass", "factual_accuracy": "fail"}),
        _snap({"policy_compliance": "pass", "factual_accuracy": "na"}, {"policy_compliance": "pass", "factual_accuracy": "pass"}),
        _snap({"policy_compliance": "fail"}, {"policy_compliance": "unavailable"}),
        _snap({"policy_compliance": "pass"}, None),
    ]
    out = gold.calibrate(snaps)
    m = {r["metric_key"]: r for r in out["metrics"]}

    policy = m["policy_compliance"]
    assert (policy["comparable"], policy["matches"], policy["not_comparable"]) == (3, 2, 2)
    assert policy["agreement"] == round(2 / 3, 4)
    assert (policy["human_failures"], policy["detected_failures"], policy["failure_recall"]) == (2, 1, 0.5)

    factual = m["factual_accuracy"]
    assert (factual["comparable"], factual["matches"], factual["agreement"]) == (2, 1, 0.5)
    assert factual["human_failures"] == 0 and factual["failure_recall"] is None  # zero denominator is N/A, not 0%

    tone = m["tone_professionalism"]
    assert tone["comparable"] == 0 and tone["agreement"] is None and tone["not_comparable"] == 5
    assert out["records"] == 5 and out["records_without_automated_result"] == 1
    assert out["overall"]["comparable"] == 5 and out["overall"]["agreement"] == round(3 / 5, 4)
    assert out["overall"]["failure_recall"] == 0.5
    assert "not statistical reliability" in out["label"]


def test_calibration_with_no_records_is_all_na():
    out = gold.calibrate([])
    assert out["records"] == 0
    assert all(r["agreement"] is None and r["failure_recall"] is None for r in out["metrics"])
    assert out["overall"]["agreement"] is None


def test_calibration_uses_the_automated_result_frozen_at_approval(db):
    conv = case_id(db, CASE_B)
    evaluate(db, conv, None)  # offline: rules only, judge unavailable
    gold.approve(db, conv, submit_review(db, conv, fail=("policy_compliance",))["revision"], clock=clock)
    evaluate(db, conv, None)  # a later evaluation does not change the frozen reference

    snap = gold.get_gold(db, gold.list_gold(db)["records"][0]["gold_id"])["snapshot"]
    assert snap["automated_reference"]["version"] == 1
    out = gold.calibration(db)
    policy = next(r for r in out["metrics"] if r["metric_key"] == "policy_compliance")
    assert policy["comparable"] == 1 and policy["failure_recall"] == 1.0  # rules caught the unauthorized payment
    relevance = next(r for r in out["metrics"] if r["metric_key"] == "relevance")
    assert relevance["comparable"] == 0  # judge unavailable: not comparable, not a disagreement
