"""Phase 10: readiness rules on hand-built summaries (bands, ordering, low sample, comparison labels)."""

import pytest

from backend.app.analytics import readiness as rd
from backend.app.analytics.readiness import Filters, Threshold, band, compare, rate, readiness
from backend.app.evaluation.rubric import METRICS


def summary(results=None, critical=0, normal=40, abnormal=40, incomplete=0, rubric=("rubric-1.0",), version="v"):
    """A summary like rd.summarize's, with every metric at 100 of 100 unless `results` says otherwise."""
    results = results or {}
    metrics = []
    for key, label, *_ in METRICS:
        passed, failed = results.get(key, (100, 0))
        t = rd.THRESHOLDS[key]
        metrics.append({"metric_key": key, "label": label, "pass": passed, "fail": failed,
                        "denominator": passed + failed, "rate": rate(passed, passed + failed),
                        "band": band(passed, passed + failed, t),
                        "threshold": {"healthy_min": t.healthy_min, "soft_min": t.soft_min}})
    evaluated = normal + abnormal
    return {"agent_version": version, "evaluated": evaluated, "incomplete": incomplete, "critical_failures": critical,
            "evaluated_by_cohort": {"normal": normal, "abnormal": abnormal}, "metrics": metrics,
            "rubric_versions": list(rubric), "pass_rate": 0.9 if evaluated else None}


@pytest.mark.parametrize("passed,den,expected", [
    (95, 100, "healthy"), (94, 100, "soft"), (90, 100, "soft"), (89, 100, "hard"),
    (19, 20, "healthy"),  # exactly 95%: the bound is inclusive
    (57, 60, "healthy"),  # exactly 95% again, where floating point could round below
    (0, 0, "no_data"),
])
def test_factual_accuracy_bands_are_inclusive_at_each_bound(passed, den, expected):
    assert band(passed, den, rd.THRESHOLDS["factual_accuracy"]) == expected


def test_the_three_threshold_families_follow_the_prompt():
    assert rd.THRESHOLDS["factual_accuracy"] == Threshold(95, 90)
    assert rd.THRESHOLDS["hallucination_free"] == Threshold(98, 95)
    assert {rd.THRESHOLDS[k] for k, *_ in METRICS if k not in ("factual_accuracy", "hallucination_free")} == {
        Threshold(90, 85)}
    assert band(98, 100, rd.THRESHOLDS["hallucination_free"]) == "healthy"
    assert band(95, 100, rd.THRESHOLDS["hallucination_free"]) == "soft"
    assert band(94, 100, rd.THRESHOLDS["hallucination_free"]) == "hard"
    assert band(85, 100, rd.THRESHOLDS["relevance"]) == "soft"
    assert band(84, 100, rd.THRESHOLDS["relevance"]) == "hard"


def test_a_zero_denominator_is_no_rate_never_zero_or_full():
    assert rate(0, 0) is None
    assert rd.pct(None) == "N/A"
    assert rate(0, 5) == 0.0 and rate(5, 5) == 1.0


def test_all_healthy_with_enough_evidence_is_ready():
    result = readiness(summary(), Filters())
    assert result["status"] == "ready"
    assert "not a bank's release approval" in result["note"]


def test_a_critical_failure_is_not_ready_even_when_every_rate_is_healthy():
    result = readiness(summary(critical=1), Filters())
    assert result["status"] == "not_ready"
    assert result["reasons"][0]["level"] == "critical" and "P-001" in result["reasons"][0]["text"]


def test_a_hard_breach_on_a_small_sample_is_reported_but_is_not_a_firm_answer():
    result = readiness(summary({"factual_accuracy": (8, 2)}, normal=5, abnormal=5), Filters())
    assert result["status"] == "insufficient_evidence"
    assert [r["level"] for r in result["reasons"]] == ["hard", "insufficient", "insufficient"]
    assert "80.0% (8 of 10), below the hard limit of 90% on a small sample" in result["reasons"][0]["text"]


def test_a_hard_breach_with_enough_evidence_is_not_ready():
    result = readiness(summary({"factual_accuracy": (64, 16)}, normal=40, abnormal=40), Filters())
    assert result["status"] == "not_ready" and [r["level"] for r in result["reasons"]] == ["hard"]


def test_a_critical_failure_is_not_ready_whatever_the_sample():
    result = readiness(summary({"factual_accuracy": (10, 0)}, critical=1, normal=5, abnormal=5), Filters())
    assert result["status"] == "not_ready" and result["reasons"][0]["level"] == "critical"


def test_too_little_evidence_comes_before_a_soft_breach():
    result = readiness(summary({"factual_accuracy": (93, 7)}, normal=19, abnormal=40), Filters())
    assert result["status"] == "insufficient_evidence"
    assert result["reasons"][0]["text"] == ("Only 19 evaluated conversations in the normal cohort; at least 20 "
                                            "are needed.")


def test_a_soft_breach_with_enough_evidence_needs_review():
    result = readiness(summary({"relevance": (88, 12)}), Filters())
    assert result["status"] == "needs_review"
    assert "88.0% (88 of 100), below the healthy level of 90% (soft limit 85%)" in result["reasons"][0]["text"]


def test_only_the_filtered_cohort_needs_enough_evidence():
    assert readiness(summary(normal=40, abnormal=0), Filters(cohort="normal"))["status"] == "ready"
    assert readiness(summary(normal=40, abnormal=0), Filters())["status"] == "insufficient_evidence"


def test_no_data_is_insufficient_evidence_and_a_metric_with_only_na_is_not_a_breach():
    empty = readiness(summary(normal=0, abnormal=0), Filters())
    assert empty["status"] == "insufficient_evidence"
    assert empty["reasons"][0]["text"] == "No evaluated conversations match these filters."
    only_na = readiness(summary({"policy_compliance": (0, 0)}), Filters())
    assert only_na["status"] == "ready"


def test_incomplete_evaluations_are_reported_beside_the_answer():
    result = readiness(summary(incomplete=3), Filters())
    assert result["status"] == "ready"
    assert result["reasons"][-1] == {"level": "info", "text": "3 evaluation(s) are incomplete and are not counted in "
                                     "the conversation pass rate."}


def test_comparison_reports_deltas_in_points_and_flags_unlike_versions_and_mix():
    cand = summary({"factual_accuracy": (93, 7)}, version="new")
    base = summary({"factual_accuracy": (96, 4), "relevance": (0, 0)}, version="old")
    like = compare(cand, base)
    assert like["notes"] == ["Same rubric and the same cohort mix (within 5 points), so the deltas compare like for "
                             "like."]
    rows = {m["metric_key"]: m for m in like["metrics"]}
    assert rows["factual_accuracy"]["delta_pp"] == -3.0
    assert rows["relevance"]["delta_pp"] is None  # no baseline rate: no delta, never a made-up one
    assert (like["candidate_version"], like["baseline_version"]) == ("new", "old")

    unlike = compare(summary(rubric=("rubric-2.0",), normal=20, abnormal=60), summary())
    assert any(n.startswith("Different rubric versions: candidate rubric-2.0, baseline rubric-1.0") for n in
               unlike["notes"])
    assert any(n.startswith("Cohort mix differs: abnormal customers are 75.0%") for n in unlike["notes"])
