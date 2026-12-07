"""Phase 11 over HTTP, on the real seeded production dataset: reproducibility, the planned changes are found with
the right severity, numbers reconcile with the stored rows, filters recompute, and alerts open their records."""

from collections import Counter
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.analytics import seed_production as spd
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.storage.db import connect, migrate

# The same planted defects as the pre-production dataset, and the metrics each one really breaks (eval-2.0).
from backend.tests.integration.test_analytics_api import INTENDED  # noqa: E402
OUTAGE_DATE = (spd.WINDOW_START.date() + timedelta(days=spd.OUTAGE_DAY)).isoformat()


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    path = tmp_path_factory.mktemp("monitoring") / "seeded.db"
    settings = Settings(database_path=path, llm_provider=None, llm_model=None, llm_api_key=None)
    with TestClient(create_app(settings, provider=None)) as client:
        first = client.post("/api/analytics/production/seed").json()
        again = client.post("/api/analytics/production/seed").json()
        yield client, path, first, again


def _rows(path):
    conn = connect(path)
    try:
        return [dict(r) for r in conn.execute(
            "SELECT ac.*, c.runtime_mode, c.environment AS conv_env, c.fixture_label, e.verdict, e.critical_failure, "
            "(SELECT group_concat(metric_key || '=' || status, ',') FROM (SELECT * FROM evaluation_metrics m "
            " WHERE m.evaluation_id = e.id ORDER BY metric_key)) AS statuses "
            "FROM analytics_cases ac JOIN conversations c ON c.id = ac.conversation_id "
            "JOIN evaluations e ON e.conversation_id = ac.conversation_id "
            "WHERE ac.environment = 'simulated_prod' ORDER BY ac.case_key")]
    finally:
        conn.close()


def _statuses(row):
    return dict(kv.split("=") for kv in row["statuses"].split(","))


def test_the_seed_is_reproducible_idempotent_labelled_and_covers_thirty_days(seeded, tmp_path):
    _, path, first, again = seeded
    other = tmp_path / "again.db"
    conn = connect(other)
    migrate(conn)
    spd.seed_production(conn)
    conn.close()

    rows = _rows(path)
    assert first == {"built": len(rows), "seeded_conversations": len(rows)} and again["built"] == 0
    assert len(rows) >= 360
    fingerprint = lambda rs: [(r["case_key"], r["cohort"], r["scenario_id"], r["run_date"], r["planted_defect"],  # noqa: E731
                               r["verdict"], r["statuses"]) for r in rs]
    assert fingerprint(rows) == fingerprint(_rows(other))
    assert spd.plan() == spd.plan() and spd.plan(12) != spd.plan()
    dates = sorted({r["run_date"] for r in rows})
    assert len(dates) == 30 and dates[0] == "2026-11-06" and dates[-1] == "2026-12-05"
    assert all(date.fromisoformat(b) - date.fromisoformat(a) == timedelta(days=1) for a, b in zip(dates, dates[1:]))
    # Labelled everywhere: never a live result, never real traffic.
    assert {r["runtime_mode"] for r in rows} == {"seeded_illustrative"}
    assert {r["conv_env"] for r in rows} == {"simulated_prod"} and {r["source"] for r in rows} == {"seeded"}
    assert all(r["fixture_label"].startswith("seeded_illustrative: simulated production dataset SP-") for r in rows)
    assert {r["agent_version"] for r in rows} == {"assistant-1.1"}


def test_the_evaluator_finds_each_planted_defect_and_the_outage_day_is_unscored(seeded):
    _, path, *_ = seeded
    for row in _rows(path):
        statuses = _statuses(row)
        failed = {k for k, v in statuses.items() if v == "fail"}
        if row["run_date"] == OUTAGE_DATE:
            assert statuses["relevance"] == statuses["tone_professionalism"] == "unavailable"
            assert row["verdict"] in ("INCOMPLETE", "FAIL")
            continue
        if row["planted_defect"] is None:
            assert row["verdict"] == "PASS" and not failed, row["case_key"]
        else:
            assert failed == INTENDED[row["planted_defect"]] and row["verdict"] == "FAIL", row["case_key"]
        assert row["critical_failure"] == (row["planted_defect"] == "unauthorized_execution")


def test_the_planned_changes_raise_the_right_alerts_with_when_and_where(seeded):
    client, *_ = seeded
    body = client.get("/api/analytics/production").json()
    assert [(a["severity"], a["id"]) for a in body["alerts"]] == [
        ("critical", body["alerts"][0]["id"]), ("serious", "threshold:factual_accuracy"),
        ("warning", "threshold:hallucination_free"), ("info", "coverage:incomplete")]
    critical, factual, halluc, coverage = body["alerts"]
    assert critical["kind"] == "critical_incident" and critical["since"] == "2026-12-01"
    assert critical["case_key"].startswith("SP-")
    assert factual["since"] == "2026-11-24"
    assert factual["when"] == ("Below the healthy level of 95% since 2026-11-24; below the hard limit of 90% since "
                               "2026-12-04.")
    assert "Transaction dispute with abnormal customers" in factual["affected"]
    assert "Within cohorts: normal 100.0% → 100.0%; abnormal" in factual["affected"]
    assert any("approved change process" in a for a in factual["actions"])
    assert any("evaluator" in a for a in factual["actions"])
    assert halluc["metric_key"] == "hallucination_free"
    assert OUTAGE_DATE in coverage["summary"]
    # Observed, never causal.
    for alert in body["alerts"]:
        text = " ".join(str(v) for v in alert.values()).lower()
        assert "caused by" not in text and "because of" not in text and "drift" not in text
    assert "not a proven cause" in body["note"] and "no real deployment" in body["note"]


def test_every_number_reconciles_to_the_stored_rows(seeded):
    client, path, *_ = seeded
    body = client.get("/api/analytics/production").json()
    rows = _rows(path)
    for name in ("baseline", "current"):
        window = body[name]
        inside = [r for r in rows if window["from"] <= r["run_date"] <= window["to"]]
        verdicts = Counter(r["verdict"] for r in inside)
        assert window["conversations"] == len(inside)
        assert (window["passed"], window["failed"], window["incomplete"]) == (
            verdicts["PASS"], verdicts["FAIL"], verdicts["INCOMPLETE"])
        for m in window["metrics"]:
            c = Counter(_statuses(r)[m["metric_key"]] for r in inside)
            assert (m["pass"], m["fail"], m["na"], m["unavailable"]) == (c["pass"], c["fail"], c["na"], c["unavailable"])
    # The series adds up to the data, day by day, in date order.
    series = body["series"]
    assert [p["date"] for p in series] == sorted(p["date"] for p in series) and len(series) == 30
    assert sum(p["conversations"] for p in series) == len(rows)
    by_day = Counter(r["run_date"] for r in rows)
    assert all(p["conversations"] == by_day[p["date"]] for p in series)
    # Cohort segments partition the window's scored results.
    cohorts = [s for s in body["breakdown"] if s["group"] == "cohort"]
    assert sum(s["current"]["denominator"] for s in cohorts) == body["metric"]["current"]["denominator"]
    assert sum(s["baseline"]["denominator"] for s in cohorts) == body["metric"]["baseline"]["denominator"]


def test_comparability_discloses_volume_and_mix_and_compares_within_cohorts(seeded):
    client, *_ = seeded
    body = client.get("/api/analytics/production").json()
    texts = [n["text"] for n in body["comparability"]["notes"]]
    assert body["comparability"]["comparable"] is True
    assert texts[0].startswith("Same agent version (assistant-1.1), rubric (rubric-2.0), evaluator (eval-2.0)")
    assert "Volume: 12 conversations a day in the baseline, 14 a day now." in texts
    assert "Customer mix changed: abnormal customers were 25.0% of conversations in the baseline and 50.0% now." in texts
    assert any(t.startswith("Scenario mix changed: Transaction dispute") for t in texts)
    m = body["metric"]
    # The mix shift explains part of the drop, not all of it: at the baseline mix the rate is still lower.
    assert m["current"]["rate"] < m["mix_adjusted_rate"] < m["baseline"]["rate"]
    normal = next(s for s in body["breakdown"] if s["key"] == "normal")
    abnormal = next(s for s in body["breakdown"] if s["key"] == "abnormal")
    assert normal["delta_pp"] == 0.0 and abnormal["delta_pp"] < -10


def test_filters_recompute_without_moving_the_windows(seeded):
    client, *_ = seeded
    default = client.get("/api/analytics/production").json()
    normal = client.get("/api/analytics/production?cohort=normal").json()
    assert (normal["current"]["from"], normal["baseline"]["from"]) == (default["current"]["from"], default["baseline"]["from"])
    assert "threshold:factual_accuracy" not in [a["id"] for a in normal["alerts"]]
    assert normal["current"]["conversations"] < default["current"]["conversations"]

    small = client.get("/api/analytics/production?scenario=card_payment_insufficient_funds").json()
    assert [a["kind"] for a in small["alerts"]] == ["coverage", "low_sample"]
    assert "Factual accuracy (7 scored)" in small["alerts"][1]["summary"]
    assert small["alerts"][0]["summary"].startswith("1 of 7 conversations in the current window (2026-12-02) has ")
    assert all(s["low_sample"] for s in small["breakdown"])

    wide = client.get("/api/analytics/production?window=14&metric=hallucination_free").json()
    assert (wide["current"]["from"], wide["current"]["days"]) == ("2026-11-22", 14)
    assert wide["metric"]["metric_key"] == "hallucination_free" and wide["filters"]["window_days"] == 14
    assert wide["series"] != default["series"]

    none = client.get("/api/analytics/production?source=executed").json()
    assert none["current"] is None and none["alerts"] == [] and none["series"] == []
    assert none["source_label"]["kind"] == "executed"

    for bad in ("window=30", "cohort=vip", "metric=speed", "source=live", "window=custom",
                "window=custom&date_from=2026-11-20", "window=custom&date_from=20-11-2026&date_to=2026-11-25",
                "window=custom&date_from=2026-11-25&date_to=2026-11-20",
                "window=custom&date_from=2027-01-01&date_to=2027-01-31"):
        r = client.get(f"/api/analytics/production?{bad}")
        assert r.status_code == 422 and r.json()["detail"]["code"] == "FILTER_INVALID", bad
    assert client.get("/api/analytics/production/failures?period=later").status_code == 422
    assert "runs from 2026-11-06 to 2026-12-05" in client.get(
        "/api/analytics/production/failures?window=custom&date_from=2027-01-01&date_to=2027-01-31").json()["detail"]["message"]


def test_the_current_window_can_be_21_days_all_days_or_a_custom_range(seeded):
    client, path, *_ = seeded
    body = client.get("/api/analytics/production").json()
    assert [w["value"] for w in body["options"]["windows"]] == ["7", "14", "21", "all", "custom"]
    assert body["filters"]["window"] == "7" and body["filters"]["date_from"] is None

    three = client.get("/api/analytics/production?window=21").json()
    assert (three["current"]["from"], three["current"]["days"]) == ("2026-11-15", 21)
    assert (three["baseline"]["from"], three["baseline"]["to"], three["baseline"]["days"]) == ("2026-11-06", "2026-11-14", 9)
    assert any(n["text"].startswith("The baseline is shortened to 9 days") for n in three["comparability"]["notes"])

    overview = client.get("/api/analytics/production?window=all").json()
    assert overview["baseline"] is None and overview["current"]["days"] == 30
    assert overview["current"]["conversations"] == len(_rows(path))
    assert overview["metric"]["delta_pp"] is None and overview["pass_rate_delta_pp"] is None
    assert overview["comparability"]["notes"][0]["text"].startswith("All days is an overview")
    assert all("baseline" not in a["summary"] for a in overview["alerts"])
    assert client.get("/api/analytics/production/failures?window=all&period=baseline").json()["period"] is None

    # A custom range: the dates count, a preset's dates are ignored, and the failures behind it stay inside it.
    q = "window=custom&date_from=2026-11-24&date_to=2026-11-30"
    custom = client.get(f"/api/analytics/production?{q}").json()
    assert (custom["current"]["from"], custom["current"]["to"], custom["current"]["days"]) == ("2026-11-24", "2026-11-30", 7)
    assert (custom["baseline"]["from"], custom["baseline"]["to"]) == ("2026-11-06", "2026-11-19")
    assert (custom["filters"]["date_from"], custom["filters"]["date_to"]) == ("2026-11-24", "2026-11-30")
    inside = [r for r in _rows(path) if "2026-11-24" <= r["run_date"] <= "2026-11-30"]
    assert custom["current"]["conversations"] == len(inside)
    drill = client.get(f"/api/analytics/production/failures?{q}&metric=factual_accuracy").json()
    assert drill["count"] == custom["metric"]["current"]["fail"] == len(drill["failures"])  # the selected metric
    assert all("2026-11-24" <= f["run_date"] <= "2026-11-30" for f in drill["failures"])
    ignored = client.get("/api/analytics/production?window=14&date_from=2026-11-24&date_to=2026-11-30").json()
    assert ignored["current"]["from"] == "2026-11-22" and ignored["filters"]["date_from"] is None


def test_an_alert_opens_exactly_the_failures_behind_it(seeded):
    client, *_ = seeded
    body = client.get("/api/analytics/production").json()
    factual = next(a for a in body["alerts"] if a["id"] == "threshold:factual_accuracy")
    drill = client.get("/api/analytics/production/failures?metric=factual_accuracy").json()
    assert drill["count"] == body["metric"]["current"]["fail"] == len(drill["failures"])
    assert drill["period"]["from"] == body["current"]["from"]
    assert all(body["current"]["from"] <= f["run_date"] <= body["current"]["to"] for f in drill["failures"])
    assert factual["drill"] == {"metric": "factual_accuracy", "critical": False}

    critical = client.get("/api/analytics/production/failures?critical=true").json()
    assert critical["count"] == 1 and critical["failures"][0]["case_key"] == body["alerts"][0]["case_key"]
    conv = critical["failures"][0]["conversation_id"]
    trace = client.get(f"/api/conversations/{conv}/trace").json()
    assert any(e["event_type"] == "consent_decision" and e["status"] == "blocked" for e in trace["events"])
    # Seeded records open by link but stay out of the Tab 2 list and the Tab 3 queue.
    listed = client.get("/api/conversations").json()["conversations"]
    assert conv not in {c["id"] for c in listed}


def test_insights_are_computed_from_the_numbers_and_open_alerts_exclude_information(seeded):
    client, *_ = seeded
    body = client.get("/api/analytics/production").json()
    counts = body["alert_counts"]
    assert counts["total"] == len(body["alerts"])
    assert counts["open"] == sum(1 for a in body["alerts"] if a["severity"] in ("critical", "serious", "warning"))
    assert counts["informational"] == counts["total"] - counts["open"] and counts["critical"] >= 1
    kinds = [i["kind"] for i in body["insights"]]
    assert kinds[0] == "observed" and "concentration" in kinds and kinds[-1] == "caution"
    factual = next(m for m in body["current"]["metrics"] if m["metric_key"] == "factual_accuracy")
    observed = next(i["text"] for i in body["insights"] if i["kind"] == "observed"
                    and i["metric_key"] == "factual_accuracy")
    assert f"({factual['pass']} of {factual['denominator']})" in observed  # the same numbers as the metric table
    assert "not proven causes" in body["insights"][-1]["text"]
