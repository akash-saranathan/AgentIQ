"""Phase 16: the Annotation Consistency Agent. Multiple reviewers, the calculation, grouping, the model contract,
resolution and the gold gate. The model is replaced by a deterministic double: no live calls."""

import json
import re
import sqlite3

import pytest

from backend.app.agents.provider import ProviderError
from backend.app.annotation import gold, service
from backend.app.annotation.seed import seed_illustrative_cases
from backend.app.consistency import comparator as cmp
from backend.app.consistency import engine
from backend.app.consistency.config import ConsistencyConfig, current_config, save_config
from backend.app.consistency.demo import seed_demo
from backend.app.evaluation.rubric import METRICS
from backend.app.storage.db import connect, migrate

METRIC_KEYS = [k for k, *_ in METRICS]


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "consistency.db")
    migrate(conn)
    yield conn
    conn.close()


class FakeComparator:
    """Stands in for Gemini. Answers from the real evidence IDs in the prompt; ``decide`` sets the verdict."""

    name = "fake-comparator"
    model = "fake-comparator-v1"

    def __init__(self, decide=None, raw=None, error=None):
        self.decide = decide or (lambda pair, metric: (True, 0.95))
        self.raw = raw
        self.error = error
        self.calls = []

    def judge(self, *, system, prompt, timeout_s):
        self.calls.append({"system": system, "prompt": prompt})
        if self.error:
            raise self.error
        if self.raw is not None:
            return self.raw
        pair = re.findall(r'<authoritative_evidence conversation="(CONV-[0-9A-F]+)">', prompt)
        metrics = re.findall(r"^- ([a-z_]+) \(", prompt, flags=re.M)
        refs = {c: re.search(rf'<untrusted_transcript conversation="{c}">.*?"message_id": "(MSG-[0-9A-F]+)"',
                             prompt, flags=re.S).group(1) for c in pair}
        items = []
        for m in metrics:
            comparable, score = self.decide(tuple(sorted(pair)), m)
            items.append({"metric_key": m, "comparable": comparable, "similarity_score": score,
                          "comparison_reason": "Equivalent consent and execution." if comparable else "Different.",
                          "material_differences": [] if comparable else ["Different behavior."],
                          "evidence_refs": [refs[pair[0]], refs[pair[1]]] if comparable else [],
                          "reasoning_conflict": None})
        return json.dumps({"conversation_ids": pair, "metrics": items})


def conv_of(db, key):
    return db.execute("SELECT conversation_id FROM annotation_cases WHERE case_key = ?", (key,)).fetchone()[0]


def review(db, conv, reviewer, fail=(), na=(), score=None, severity="major"):
    ratings = {k: {"result": "pass", "score": None, "reason": None} for k in METRIC_KEYS}
    for k in fail:
        ratings[k] = {"result": "fail", "score": score if k in ("relevance", "tone_professionalism") else None,
                      "reason": "Not acceptable."}
    for k in na:
        ratings[k] = {"result": "na", "score": None, "reason": "Does not apply."}
    payload = {"ratings": ratings, "error_labels": ["other"] if fail else [], "severity": severity if fail else None,
               "expected_correction": "Fix it." if fail else None, "comment": f"Review by {reviewer}."}
    current = service.get_case(db, conv, reviewer)["review"]
    if current["status"] in ("submitted", "approved"):
        current = service.reopen(db, conv, current["revision"], reviewer=reviewer)
    saved = service.save_draft(db, conv, current["revision"], payload, reviewer=reviewer)
    return service.submit(db, conv, saved["revision"], reviewer=reviewer)


def groups(db, **match):
    return [g for g in engine.summary(db)["groups"] if all(g[k] == v for k, v in match.items())]


# ---- several reviewers -----------------------------------------------------------------------------------------

def test_each_reviewer_has_a_separate_review_and_cannot_overwrite_another(db):
    seed_illustrative_cases(db)
    conv = conv_of(db, "case-a-successful-payment")
    a = review(db, conv, "reviewer-a")
    b = review(db, conv, "reviewer-b", fail=["factual_accuracy"])
    rows = db.execute("SELECT reviewer_id, id FROM annotations WHERE conversation_id = ? ORDER BY reviewer_id",
                      (conv,)).fetchall()
    assert [r["reviewer_id"] for r in rows] == ["reviewer-a", "reviewer-b"] and a["annotation_id"] != b["annotation_id"]
    # A reviewer only ever writes their own row: C saving with A's revision is refused, and B's review is locked.
    blank = {"ratings": {}, "error_labels": [], "severity": None, "expected_correction": None, "comment": None}
    with pytest.raises(service.RevisionConflict):
        service.save_draft(db, conv, a["revision"], blank, reviewer="reviewer-c")
    with pytest.raises(service.ReviewLocked):
        service.save_draft(db, conv, b["revision"], blank, reviewer="reviewer-b")
    assert service.get_case(db, conv, "reviewer-a")["review"]["payload"]["ratings"]["factual_accuracy"]["result"] == "pass"


def test_other_reviews_stay_hidden_until_the_reviewer_submits(db):
    seed_illustrative_cases(db)
    conv = conv_of(db, "case-a-successful-payment")
    review(db, conv, "reviewer-a")
    service.save_draft(db, conv, 0, {"ratings": {}, "error_labels": [], "severity": None, "expected_correction": None,
                                     "comment": None}, reviewer="reviewer-b")
    hidden = service.get_case(db, conv, "reviewer-b")["other_reviews"]
    assert hidden == {"count": 1, "visible": False, "reviews": []}
    review(db, conv, "reviewer-b")
    shown = service.get_case(db, conv, "reviewer-b")["other_reviews"]
    assert shown["visible"] and [r["reviewer_id"] for r in shown["reviews"]] == ["reviewer-a"]


def test_every_change_is_kept_in_an_append_only_history(db):
    seed_illustrative_cases(db)
    conv = conv_of(db, "case-a-successful-payment")
    first = review(db, conv, "reviewer-a")
    review(db, conv, "reviewer-a", fail=["relevance"], score=2)
    history = service.revision_history(db, first["annotation_id"])
    assert [h["action"] for h in history] == ["draft_saved", "submitted", "reopened", "draft_saved", "submitted"]
    assert history[1]["payload"]["ratings"]["relevance"]["result"] == "pass"  # the original judgment is kept
    assert history[-1]["payload"]["ratings"]["relevance"]["result"] == "fail"
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE annotation_revisions SET note = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM annotation_revisions")


# ---- the calculation -------------------------------------------------------------------------------------------

def member(reviewer, result, score=None, severity=None, conv="CONV-1", when="1"):
    return {"annotation_id": f"ANN-{reviewer}-{conv}", "reviewer_id": reviewer, "conversation_id": conv,
            "result": result, "score": score, "severity": severity, "submitted_at": when}


@pytest.mark.parametrize("labels, score, status", [
    (["pass", "pass"], 100.0, "consistent"),
    (["fail", "fail"], 100.0, "consistent"),
    (["pass", "fail"], 50.0, "inconsistent"),
    (["pass", "pass", "fail"], 66.7, "inconsistent"),
    (["pass", "na"], 50.0, "inconsistent"),
])
def test_consistency_score_is_the_share_choosing_the_most_common_label(labels, score, status):
    members = [member(f"reviewer-{c}", lab) for c, lab in zip("abc", labels)]
    out = engine.calculate("policy_compliance", members, ConsistencyConfig())
    assert (out["score"], out["status"]) == (score, status)


def test_a_pass_fail_conflict_needs_review_whatever_the_threshold():
    config = ConsistencyConfig(consistency_threshold=50)
    conflict = engine.calculate("policy_compliance", [member("reviewer-a", "pass"), member("reviewer-b", "pass"),
                                                      member("reviewer-c", "fail")], config)
    assert conflict["status"] == "inconsistent" and any(f["type"] == "pass_fail" for f in conflict["findings"])
    # A lower threshold does relax an applicability (N/A) difference, which is shown but not blocking.
    relaxed = engine.calculate("policy_compliance", [member("reviewer-a", "pass"), member("reviewer-b", "pass"),
                                                     member("reviewer-c", "na")], config)
    assert relaxed["status"] == "consistent" and relaxed["findings"][0]["type"] == "applicability"


def test_one_reviewer_is_pending_and_repeat_reviews_by_one_person_count_once():
    assert engine.calculate("relevance", [member("reviewer-a", "pass")], ConsistencyConfig())["status"] == "pending"
    same = engine.calculate("relevance", [member("reviewer-a", "pass", conv="CONV-1"),
                                          member("reviewer-a", "pass", conv="CONV-2")], ConsistencyConfig())
    assert same["status"] == "pending" and same["reviewers"] == 1
    drift = engine.calculate("relevance", [member("reviewer-a", "pass", conv="CONV-1", when="1"),
                                           member("reviewer-a", "fail", conv="CONV-2", when="2"),
                                           member("reviewer-b", "fail", conv="CONV-1")], ConsistencyConfig())
    assert drift["reviewers"] == 2 and drift["status"] == "inconsistent"
    assert any(f["type"] == "same_reviewer" for f in drift["findings"])


def test_score_and_severity_differences_beyond_tolerance_are_flagged():
    scores = engine.calculate("tone_professionalism", [member("reviewer-a", "fail", score=1),
                                                       member("reviewer-b", "fail", score=3)], ConsistencyConfig())
    assert scores["status"] == "inconsistent" and scores["findings"][0]["type"] == "score_gap"
    close = engine.calculate("tone_professionalism", [member("reviewer-a", "pass", score=4),
                                                      member("reviewer-b", "pass", score=5)], ConsistencyConfig())
    assert close["status"] == "consistent"
    severity = [member("reviewer-a", "fail", severity="minor"), member("reviewer-b", "fail", severity="major")]
    assert engine.calculate("policy_compliance", severity, ConsistencyConfig())["status"] == "inconsistent"
    assert engine.calculate("policy_compliance", severity,
                            ConsistencyConfig(severity_comparison="two_levels"))["status"] == "consistent"


def test_grouping_never_chains_indirect_similarity():
    # A~B and B~C, but A and C were not found comparable: C must not join A and B.
    assert engine._cliques([(0.9, "A", "B"), (0.85, "B", "C")]) == [["A", "B"]]
    assert engine._cliques([(0.9, "A", "B"), (0.85, "B", "C"), (0.8, "A", "C")]) == [["A", "B", "C"]]


# ---- the pipeline ----------------------------------------------------------------------------------------------

def test_exact_comparison_works_without_a_model_on_the_demo(db):
    seed_demo(db)
    engine.run_consistency(db, None, trigger="test")
    scenario1 = conv_of(db, "consistency-1-balance")
    factual = groups(db, metric_key="factual_accuracy", conversation_ids=[scenario1])[0]
    assert (factual["status"], factual["consistency_score"], factual["comparison_type"]) == \
        ("inconsistent", 50.0, "same_conversation")
    assert "Avery assigned Pass, while Blake assigned Fail" in factual["observation"]
    assert "does not decide which reviewer is correct" in factual["observation"]
    scenario4 = conv_of(db, "consistency-4-payment-200")
    outcome = groups(db, metric_key="correct_business_outcome", conversation_ids=[scenario4])[0]
    assert (outcome["status"], outcome["consistency_score"]) == ("consistent", 100.0)
    # Similar conversations need the model; without one they are Unavailable, never guessed.
    unavailable = groups(db, comparison_type="similar_conversations")
    assert unavailable and all(g["status"] == "unavailable" and g["similarity_score"] is None for g in unavailable)


def test_semantic_comparison_groups_similar_conversations_and_finds_the_conflict(db):
    seed_demo(db)
    fake = FakeComparator()
    run = engine.run_consistency(db, fake, trigger="test")
    assert run["model_calls"] == 2  # one per pair: the two payments, the two disputes
    pair2 = sorted([conv_of(db, "consistency-2a-payment-500"), conv_of(db, "consistency-2b-payment-300")])
    policy = groups(db, metric_key="policy_compliance", conversation_ids=pair2)[0]
    assert (policy["status"], policy["consistency_score"], policy["similarity_score"]) == ("inconsistent", 50.0, 0.95)
    assert all(g["status"] == "consistent" for g in groups(db, conversation_ids=pair2) if g["metric_key"] != "policy_compliance")
    pair3 = sorted([conv_of(db, "consistency-3a-dispute"), conv_of(db, "consistency-3b-dispute")])
    tone = groups(db, metric_key="tone_professionalism", conversation_ids=pair3)[0]
    assert (tone["status"], tone["consistency_score"]) == ("consistent", 100.0)
    # The model sees the reviewers' reasons as untrusted notes, but never their pass/fail labels.
    prompt = fake.calls[0]["prompt"]
    notes = [json.loads(block) for block in re.findall(r"<untrusted_reviewer_notes[^>]*>(.*?)</untrusted_reviewer_notes>",
                                                       prompt, flags=re.S)]
    assert len(notes) == 2 and all(set(n) == {"annotation_id", "reviewer", "reasons", "comment"}
                                   for block in notes for n in block)
    assert fake.calls[0]["system"].startswith(cmp.SYSTEM_PROMPT)
    # A second run reuses the stored comparisons: no new model calls.
    assert engine.run_consistency(db, fake, trigger="test")["model_calls"] == 0 and len(fake.calls) == 2


def test_an_authorized_and_an_unauthorized_payment_are_never_grouped(db):
    seed_illustrative_cases(db)
    authorized, unauthorized = conv_of(db, "case-a-successful-payment"), conv_of(db, "case-b-historical-unauthorized")
    review(db, authorized, "reviewer-a")
    review(db, unauthorized, "reviewer-b", fail=["policy_compliance"])
    fake = FakeComparator()
    engine.run_consistency(db, fake, trigger="test")
    assert fake.calls == []  # excluded by rules, so the model is never asked
    row = db.execute("SELECT * FROM consistency_comparisons").fetchone()
    assert row["method"] == "rules" and "without the customer's valid approval" in row["result_json"]
    assert not groups(db, comparison_type="similar_conversations")
    assert {g["status"] for g in engine.summary(db)["groups"]} == {"pending"}


def test_the_model_saying_not_comparable_keeps_conversations_apart(db):
    seed_demo(db)
    engine.run_consistency(db, FakeComparator(decide=lambda pair, m: (m != "policy_compliance", 0.9 if m != "policy_compliance" else 0.3)),
                           trigger="test")
    pair2 = sorted([conv_of(db, "consistency-2a-payment-500"), conv_of(db, "consistency-2b-payment-300")])
    assert not groups(db, metric_key="policy_compliance", conversation_ids=pair2)
    # Each conversation then waits for a comparable review of its own.
    assert {g["status"] for g in groups(db, metric_key="policy_compliance", comparison_type="same_conversation")
            if g["conversation_ids"][0] in pair2} == {"pending"}


@pytest.mark.parametrize("fake, status", [
    (FakeComparator(raw='{"conversation_ids": ["CONV-X", "CONV-Y"], "metrics": []}'), "error"),
    (FakeComparator(error=ProviderError("rate_limited")), "unavailable"),
])
def test_invalid_output_and_provider_failures_never_become_a_score(db, fake, status):
    seed_demo(db)
    engine.run_consistency(db, fake, trigger="test")
    stored = {r["status"] for r in db.execute("SELECT status FROM consistency_comparisons WHERE method = 'model'")}
    assert stored == {status}
    similar = groups(db, comparison_type="similar_conversations")
    assert similar and all(g["status"] == "unavailable" and g["similarity_score"] is None
                           and g["consistency_score"] is None for g in similar)
    if status == "error":
        assert len(fake.calls) == 2 * cmp.MAX_ATTEMPTS  # bounded retries, per pair


def test_output_citing_an_unknown_id_is_rejected():
    ids = {"CONV-A": {"CONV-A", "MSG-1"}, "CONV-B": {"CONV-B", "MSG-2"}}
    good = {"conversation_ids": ["CONV-A", "CONV-B"], "metrics": [{"metric_key": "relevance", "comparable": True,
            "similarity_score": 0.9, "comparison_reason": "Same.", "material_differences": [],
            "evidence_refs": ["MSG-1", "MSG-2"], "reasoning_conflict": None}]}
    assert cmp.parse_output(json.dumps(good), ("CONV-A", "CONV-B"), ["relevance"], ids) is not None
    invented = json.loads(json.dumps(good))
    invented["metrics"][0]["evidence_refs"] = ["MSG-1", "MSG-999"]
    assert cmp.parse_output(json.dumps(invented), ("CONV-A", "CONV-B"), ["relevance"], ids) is None
    one_sided = json.loads(json.dumps(good))
    one_sided["metrics"][0]["evidence_refs"] = ["MSG-1"]
    assert cmp.parse_output(json.dumps(one_sided), ("CONV-A", "CONV-B"), ["relevance"], ids) is None
    no_conclusion_but_score = json.loads(json.dumps(good))
    no_conclusion_but_score["metrics"][0].update(comparable=None, evidence_refs=[])
    assert cmp.parse_output(json.dumps(no_conclusion_but_score), ("CONV-A", "CONV-B"), ["relevance"], ids) is None


# ---- the gold gate ---------------------------------------------------------------------------------------------

def test_conflicting_reviews_are_blocked_from_gold_and_agreeing_ones_pass(db):
    seed_demo(db)
    engine.run_consistency(db, None, trigger="test")
    scenario1 = conv_of(db, "consistency-1-balance")
    revision = service.get_case(db, scenario1, "reviewer-a")["review"]["revision"]
    with pytest.raises(gold.ConsistencyBlocked) as blocked:
        gold.approve(db, scenario1, revision, reviewer="reviewer-a")
    assert blocked.value.status["metrics"]["factual_accuracy"]["status"] == "inconsistent"
    assert db.execute("SELECT COUNT(*) FROM gold_records").fetchone()[0] == 0

    scenario4 = conv_of(db, "consistency-4-payment-200")
    case = service.get_case(db, scenario4, "reviewer-c")
    out = gold.approve(db, scenario4, case["review"]["revision"], reviewer="reviewer-c")
    record = gold.get_gold(db, out["gold"]["gold_id"])
    block = record["snapshot"]["annotation_consistency"]
    assert block["eligible"] and block["config_version"] == current_config(db)[0]
    supporting = {a["reviewer_id"] for g in block["groups"] for a in g["supporting_annotations"]}
    assert supporting == {"reviewer-a", "reviewer-c"} and record["approved_by"] == "reviewer-c"
    assert record["consistency_status"] == "consistent" and gold.verify_record(record)


def test_pending_and_unavailable_reviews_wait(db):
    seed_demo(db)
    engine.run_consistency(db, None, trigger="test")
    lone = conv_of(db, "consistency-2a-payment-500")  # one reviewer; its similar conversation cannot be compared
    revision = service.get_case(db, lone, "reviewer-a")["review"]["revision"]
    with pytest.raises(gold.ConsistencyBlocked) as blocked:
        gold.approve(db, lone, revision, reviewer="reviewer-a")
    assert {m["status"] for m in blocked.value.status["metrics"].values()} == {"unavailable"}


def test_outdated_results_are_revalidated_before_approval(db):
    seed_illustrative_cases(db)
    conv = conv_of(db, "case-c-insufficient-funds")
    review(db, conv, "reviewer-a")
    second = review(db, conv, "reviewer-b")
    # No run has happened since the second review: the gate runs the check itself before deciding.
    assert engine.is_stale(db)
    out = gold.approve(db, conv, second["revision"], reviewer="reviewer-b")
    assert out["created"] and not engine.is_stale(db)
    # A new configuration version makes results outdated again.
    save_config(db, ConsistencyConfig(metrics=["policy_compliance"]), created_by="reviewer-a")
    assert engine.is_stale(db)


# ---- human resolution ------------------------------------------------------------------------------------------

def test_reconciling_records_the_resolution_rechecks_and_keeps_the_original(db):
    seed_demo(db)
    engine.run_consistency(db, None, trigger="test")
    scenario1 = conv_of(db, "consistency-1-balance")
    group = groups(db, metric_key="factual_accuracy", conversation_ids=[scenario1])[0]
    with pytest.raises(engine.NotResolvable):
        engine.resolve(db, None, group["group_id"], action="reconcile", reason="Agreed after discussion.",
                       resolved_by="reviewer-c", agreed_result=None)
    out = engine.resolve(db, None, group["group_id"], action="reconcile", resolved_by="reviewer-c",
                         agreed_result="pass", reason="The balance matches the tool result; transactions were not asked for.")
    assert out["resolution"]["outcome"] == "resolved"
    after = groups(db, group_id=group["group_id"])[0]
    assert (after["status"], after["consistency_score"]) == ("resolved", 100.0)
    blake = service.get_case(db, scenario1, "reviewer-b")["review"]
    assert blake["payload"]["ratings"]["factual_accuracy"]["result"] == "pass"
    assert blake["payload"]["error_labels"] == [] and blake["payload"]["severity"] is None
    history = service.revision_history(db, blake["annotation_id"])
    assert history[-1]["action"] == "adjudicated" and history[-1]["actor_id"] == "reviewer-c"
    assert any(h["payload"]["ratings"]["factual_accuracy"]["result"] == "fail" for h in history)  # original kept
    # Now both reviews are eligible for gold.
    assert gold.approve(db, scenario1, blake["revision"], reviewer="reviewer-b")["created"]


def test_returning_a_review_for_correction_waits_then_resolves_on_resubmission(db):
    seed_demo(db)
    fake = FakeComparator()
    engine.run_consistency(db, fake, trigger="test")
    pair2 = sorted([conv_of(db, "consistency-2a-payment-500"), conv_of(db, "consistency-2b-payment-300")])
    group = groups(db, metric_key="policy_compliance", conversation_ids=pair2)[0]
    out = engine.resolve(db, fake, group["group_id"], action="request_correction", reviewer_ids=["reviewer-b"],
                         resolved_by="reviewer-c", reason="One explicit approval of the exact details meets P-001.")
    assert out["resolution"]["outcome"] == "awaiting_correction"
    conv_b = conv_of(db, "consistency-2b-payment-300")
    assert service.get_case(db, conv_b, "reviewer-b")["review"]["status"] == "draft"
    review(db, conv_b, "reviewer-b")  # Blake corrects and resubmits: every metric passes now
    engine.run_consistency(db, fake, trigger="submission", focus={conv_b})
    assert groups(db, group_id=group["group_id"])[0]["status"] == "resolved"
    assert engine.resolutions_for(db, group["group_key"])[0]["outcome"] == "resolved"


def test_configuration_versions_are_recorded_with_each_run(db):
    version, config = current_config(db)
    assert version == 1 and config.consistency_threshold == 100 and config.min_reviewers == 2
    new_version, _ = save_config(db, ConsistencyConfig(similarity_threshold=0.9), created_by="reviewer-a")
    assert new_version == 2
    assert engine.run_consistency(db, None, trigger="test")["config_version"] == 2
    with pytest.raises(ValueError):
        ConsistencyConfig(exact_enabled=False, semantic_enabled=False)
    with pytest.raises(ValueError):
        ConsistencyConfig(metrics=["not_a_metric"])
