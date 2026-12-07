"""Phase 11 monitoring rules on hand-built records: windows, pooling, thresholds, sample size, mix, alerts."""

from datetime import date, timedelta

import pytest

from backend.app.analytics import monitoring as mon
from backend.app.analytics.monitoring import Period

START = date(2026, 11, 6)


def day(i: int) -> str:
    return (START + timedelta(days=i)).isoformat()


def rec(i: int, *, statuses: dict[str, str] | None = None, cohort: str = "normal", scenario: str = "dispute_pending_charge",
        verdict: str | None = None, critical: bool = False, rubric: str = "rubric-1.0", n: int = 0) -> dict:
    statuses = statuses or {}
    if verdict is None:
        verdict = "FAIL" if "fail" in statuses.values() else "INCOMPLETE" if "unavailable" in statuses.values() else "PASS"
    return {"conversation_id": f"CONV-{i}-{n}-{cohort}-{scenario}", "case_key": f"SP-{i:02d}{n:02d}", "run_date": day(i),
            "cohort": cohort, "scenario_id": scenario, "agent_version": "assistant-1.1", "evaluation_id": f"E{i}-{n}",
            "verdict": verdict, "critical_failure": int(critical), "rubric_version": rubric,
            "evaluator_version": "eval-1.0", "metrics": {k: {"status": v} for k, v in statuses.items()}}


def factual(i: int, passed: int, failed: int, **kw) -> list[dict]:
    return ([rec(i, statuses={"factual_accuracy": "pass"}, n=n, **kw) for n in range(passed)] +
            [rec(i, statuses={"factual_accuracy": "fail"}, n=100 + n, **kw) for n in range(failed)])


def test_windows_are_anchored_to_the_data_and_never_overlap():
    base, cur = mon.periods("2026-11-06", "2026-12-05", 7)
    assert (base.start.isoformat(), base.end.isoformat(), base.days) == ("2026-11-06", "2026-11-19", 14)
    assert (cur.start.isoformat(), cur.end.isoformat(), cur.days) == ("2026-11-29", "2026-12-05", 7)
    base, cur = mon.periods("2026-11-06", "2026-12-05", 14)
    assert cur.start.isoformat() == "2026-11-22" and base.end.isoformat() == "2026-11-19"
    # Short history: the baseline is cut so it ends the day before the current window; none if nothing is left.
    base, cur = mon.periods("2026-11-06", "2026-11-15", 7)
    assert (base.start.isoformat(), base.end.isoformat(), cur.start.isoformat()) == ("2026-11-06", "2026-11-08", "2026-11-09")
    assert mon.periods("2026-11-06", "2026-11-12", 7)[0] is None
    assert mon.periods(None, None, 7) == (None, None)


def test_the_window_can_be_21_days_all_days_or_a_custom_range():
    # 21 days: the baseline is shortened to the 9 days before it.
    base, cur = mon.periods("2026-11-06", "2026-12-05", "21")
    assert (cur.start.isoformat(), cur.days) == ("2026-11-15", 21)
    assert (base.start.isoformat(), base.end.isoformat(), base.days) == ("2026-11-06", "2026-11-14", 9)
    # All days: the whole span, and no baseline at all, so nothing is compared.
    base, cur = mon.periods("2026-11-06", "2026-12-05", "all")
    assert base is None and (cur.start.isoformat(), cur.end.isoformat(), cur.days) == ("2026-11-06", "2026-12-05", 30)
    # Custom: the given days; a range that runs past the data is trimmed to it.
    base, cur = mon.periods("2026-11-06", "2026-12-05", "custom", "2026-11-25", "2026-11-30")
    assert (cur.start.isoformat(), cur.end.isoformat()) == ("2026-11-25", "2026-11-30")
    assert (base.start.isoformat(), base.end.isoformat()) == ("2026-11-06", "2026-11-19")
    base, cur = mon.periods("2026-11-06", "2026-12-05", "custom", "2026-11-10", "2026-12-31")
    assert (cur.start.isoformat(), cur.end.isoformat()) == ("2026-11-10", "2026-12-05")
    assert (base.start.isoformat(), base.end.isoformat()) == ("2026-11-06", "2026-11-09")
    assert mon.periods("2026-11-06", "2026-12-05", "custom", "2026-11-01", "2026-11-20")[0] is None
    with pytest.raises(mon.WindowError, match="runs from 2026-11-06 to 2026-12-05"):
        mon.periods("2026-11-06", "2026-12-05", "custom", "2026-12-10", "2026-12-20")


def test_the_page_says_when_the_baseline_is_shortened_or_absent():
    records = [r for i in range(21) for r in factual(i, 10, 0)]
    base, cur = mon.periods(day(0), day(20), "custom", day(9), day(15))
    notes = [n["text"] for n in mon.comparability(mon.window_summary(records, base), mon.window_summary(records, cur))["notes"]]
    assert notes[0] == f"The baseline is shortened to 9 days ({day(0)} to {day(8)}) so it ends before the current window starts."
    base, cur = mon.periods(day(0), day(20), "all")
    notes = mon.comparability(None, mon.window_summary(records, cur), "all")["notes"]
    assert notes[0]["text"].startswith("All days is an overview of the whole dataset: there is no baseline")


def test_series_is_in_date_order_fills_empty_days_and_pools_counts_rather_than_averaging_rates():
    records = factual(0, 1, 1) + factual(2, 30, 0)  # day 1 has no conversations
    points = mon.series(records, "factual_accuracy", day(0), day(2))
    assert [p["date"] for p in points] == [day(0), day(1), day(2)]
    assert points[1]["conversations"] == 0 and points[1]["rolling"]["denominator"] == 2
    last = points[2]["rolling"]
    # Pooled: 31 of 32. The average of the daily rates (50% and 100%) would be 75%.
    assert (last["pass"], last["denominator"]) == (31, 32) and abs(last["rate"] - 31 / 32) < 1e-9
    assert points[0]["rolling"]["low_sample"] and not last["low_sample"]
    assert points[0]["rolling"]["partial"] and last["days"] == 3


def test_the_rolling_window_is_seven_days():
    records = [r for i in range(10) for r in factual(i, 10, 0 if i < 9 else 10)]
    points = mon.series(records, "factual_accuracy", day(0), day(9))
    assert points[9]["rolling"]["days"] == 7 and points[9]["rolling"]["denominator"] == 80
    assert not points[6]["rolling"]["partial"] and points[5]["rolling"]["partial"]


def _alerts(records, base_days=range(0, 14), window="7", range_from=None, range_to=None):
    base, cur = mon.periods(day(0), day(20), window, range_from, range_to)
    b, c = mon.window_summary(records, base), mon.window_summary(records, cur)
    segs = {k: mon.breakdown(records, base, cur, k) for k in mon.METRIC_KEYS}
    ser = {k: mon.series(records, k, day(0), day(20)) for k in mon.METRIC_KEYS}
    return mon.alerts(records, b, c, cur, segs, ser, window)


def _baseline():
    return [r for i in range(14) for r in factual(i, 10, 0)]


def test_threshold_boundaries_are_inclusive_and_set_the_severity():
    # Current window: days 14-20 (7 days); 100 scored results in all.
    def current(passed):
        return [r for i in range(14, 20) for r in factual(i, 14, 0)] + factual(20, passed - 84, 100 - passed)

    assert [a["id"] for a in _alerts(_baseline() + current(95))] == []                       # 95% = healthy
    warn = _alerts(_baseline() + current(94))
    assert [(a["id"], a["severity"]) for a in warn] == [("threshold:factual_accuracy", "warning")]
    assert [a["severity"] for a in _alerts(_baseline() + current(90))] == ["warning"]        # 90% = soft
    hard = _alerts(_baseline() + current(89))[0]                                               # 89% = hard
    assert hard["severity"] == "serious" and hard["title"] == "Factual accuracy: hard breach"
    assert "89.0% (89 of 100) in the last 7 days" in hard["summary"] and "−11.0 pp" in hard["summary"]


def test_alerts_follow_a_custom_range_that_ends_before_the_data_does():
    # A breach on days 14-16 that has recovered by day 20. A range over days 14-16 alerts and dates the breach inside
    # the range, although the series runs on to day 20 above the threshold, where a run that must end on the last day
    # of data would find nothing.
    records = _baseline() + [r for i in range(14, 17) for r in factual(i, 30, 5)] + \
        [r for i in range(17, 21) for r in factual(i, 200, 0)]
    found = _alerts(records, window="custom", range_from=day(14), range_to=day(16))
    hard = next(a for a in found if a["id"] == "threshold:factual_accuracy")
    assert f"85.7% (90 of 105) from {day(14)} to {day(16)}, against 100.0% in the baseline" in hard["summary"]
    assert hard["since"] == day(14)
    assert [a["id"] for a in _alerts(records)] == []  # the last 7 days are healthy again


def test_the_all_days_overview_alerts_without_a_baseline():
    records = [r for i in range(21) for r in factual(i, 9, 1)]
    soft = next(a for a in _alerts(records, window="all") if a["id"] == "threshold:factual_accuracy")
    assert soft["summary"].startswith("90.0% (189 of 210) across all 21 days. Healthy from")
    assert "baseline" not in soft["summary"]


def test_a_low_sample_raises_no_threshold_alert_but_says_so():
    found = _alerts(_baseline() + factual(18, 5, 5))
    assert [a["kind"] for a in found] == ["low_sample"]
    assert "Factual accuracy (10 scored)" in found[0]["summary"]


def test_a_critical_incident_is_always_raised_first_whatever_the_sample():
    records = _baseline() + [rec(19, statuses={"policy_compliance": "fail"}, critical=True, scenario="card_payment_success")]
    found = _alerts(records)
    assert found[0]["severity"] == "critical" and found[0]["kind"] == "critical_incident"
    assert found[0]["since"] == day(19) and found[0]["drill"] == {"metric": "policy_compliance", "critical": True}
    assert any("rollback" in a for a in found[0]["actions"]) and not any("automatic" in a.lower() and "will" in a.lower()
                                                                        for a in found[0]["actions"])


def test_coverage_counts_conversations_whose_judged_metrics_were_unavailable():
    records = _baseline() + [r for i in range(14, 21) for r in factual(i, 15, 0)] + [
        rec(20, statuses={"factual_accuracy": "pass", "relevance": "unavailable"}, n=50),
        rec(20, statuses={"factual_accuracy": "fail", "relevance": "unavailable"}, n=51)]
    coverage = [a for a in _alerts(records) if a["kind"] == "coverage"][0]
    assert coverage["severity"] == "info" and coverage["since"] == day(20)
    assert "2 of 107 conversations" in coverage["summary"]
    assert "1 of these evaluations is incomplete and 1 failed on a rule check regardless" in coverage["summary"]


def test_since_is_the_start_of_the_latest_unbroken_breach_and_skips_low_sample_days():
    def point(d, passed, den, low=False):
        return {"date": d, "rolling": {"pass": passed, "denominator": den, "rate": passed / den if den else None,
                                       "low_sample": low}}
    points = [point("a", 99, 100), point("b", 90, 100), point("c", 99, 100), point("d", 90, 100),
              point("e", 1, 2, low=True), point("f", 93, 100)]
    assert mon._since(points, 95) == "d"
    assert mon._since(points, 92) is None  # the last day is above 92%
    assert mon._since([point("a", 90, 100)], 95) == "a"


def test_within_cohort_comparison_and_mix_adjustment_separate_mix_from_performance():
    # Baseline: 75 normal (all pass) and 25 abnormal (24 pass). Current: 50 / 50, abnormal 40 of 50.
    base = [r for i in range(5) for r in factual(i, 15, 0)] + [r for i in range(5) for r in factual(i, 5, 0, cohort="abnormal")]
    base[-1]["metrics"]["factual_accuracy"]["status"] = "fail"
    cur = [r for i in range(15, 20) for r in factual(i, 10, 0)] + \
          [r for i in range(15, 20) for r in factual(i, 8, 2, cohort="abnormal")]
    records = base + cur
    bp, cp = Period(START, START + timedelta(days=13)), Period(START + timedelta(days=14), START + timedelta(days=20))
    segs = mon.breakdown(records, bp, cp, "factual_accuracy")
    cohort = {s["key"]: s for s in segs if s["group"] == "cohort"}
    assert cohort["normal"]["delta_pp"] == 0.0 and cohort["abnormal"]["delta_pp"] == -16.0
    # At the baseline mix (75% normal, 25% abnormal): 0.75 * 100% + 0.25 * 80% = 95%. The raw current rate is 90%.
    assert abs(mon.mix_adjusted(segs) - 0.95) < 1e-9
    b, c = mon.window_summary(records, bp), mon.window_summary(records, cp)
    texts = [n["text"] for n in mon.comparability(b, c)["notes"]]
    assert "Customer mix changed: abnormal customers were 25.0% of conversations in the baseline and 50.0% now." in texts
    assert mon.comparability(b, c)["comparable"] is True


def test_a_different_rubric_makes_the_windows_not_comparable():
    records = factual(0, 30, 0) + factual(20, 30, 0, rubric="rubric-2.0")
    base, cur = mon.periods(day(0), day(20), 7)
    result = mon.comparability(mon.window_summary(records, base), mon.window_summary(records, cur))
    assert result["comparable"] is False
    assert any("rubric differs: baseline rubric-1.0, current rubric-2.0" in n["text"] for n in result["notes"])
    assert mon.comparability(None, None)["comparable"] is False


def test_not_applicable_is_never_a_rate():
    records = [rec(i, statuses={"policy_compliance": "na"}, n=n) for i in range(21) for n in range(3)]
    base, cur = mon.periods(day(0), day(20), 7)
    m = next(x for x in mon.window_summary(records, cur)["metrics"] if x["metric_key"] == "policy_compliance")
    assert (m["rate"], m["band"], m["na"], m["denominator"]) == (None, "no_data", 21, 0)
    seg = mon.breakdown(records, base, cur, "policy_compliance")[0]
    assert seg["delta_pp"] is None and seg["current"]["rate"] is None
    assert _alerts(records) == []


def test_the_source_label_never_claims_live_traffic():
    for source in ("seeded", "executed", "all"):
        text = mon.source_label(source)["text"]
        assert text.startswith("Simulated production")
        assert "live model" not in text and ("not live traffic" in text or "pre-production" in text)
