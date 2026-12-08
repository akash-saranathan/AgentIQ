"""Simulated production monitoring, computed from stored evaluations (Phase 11).

Rules (D-106 to D-109):
- Two windows anchored to the data, never to the filters: the baseline is the first 14 days, the current window is
  the last 7, 14 or 21 days, or a custom range inside the data. The baseline is cut short so it ends before the
  current window, and the page says so. "All days" is an overview of the whole span with no baseline, so nothing is
  compared (D-122). Changing a filter recomputes the numbers but never moves the windows.
- Rates are pooled from counts (pass / (pass + fail)); N/A, unavailable and error are counted, never scored. A zero
  denominator gives no rate. Bands use the same versioned thresholds as pre-production, inclusive at the bound.
- The time series is a trailing 7-day pooled rate per day. A point with fewer than 20 scored results is marked
  low sample, and a point with fewer than 7 days behind it is marked partial.
- Alerts say what was observed (a breach, an incident, missing coverage), when it started and where the failures
  are. They never name a cause: mix, input, tool, model and evaluator changes are listed as things to check.
- Nothing here acts on the agent. Rollback is only ever a recommendation, through an approved process.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from backend.app.analytics.readiness import (COHORTS, FLOW_OF, METRIC_DEFINITIONS, MIN_COHORT_SAMPLE, THRESHOLD_VERSION,
                                             THRESHOLDS, Filters, _metric_rows, _rows, band, failures, options, pct,
                                             rate)
from backend.app.domain.fixtures import scenario_name
from backend.app.evaluation.rubric import METRICS
from backend.app.versions import POLICY_VERSION

ENVIRONMENT = "simulated_prod"
BASELINE_DAYS = 14
PRESETS = (7, 14, 21)
WINDOWS = (*(str(d) for d in PRESETS), "all", "custom")
WINDOW_LABELS = {"7": "Last 7 days", "14": "Last 14 days", "21": "Last 21 days",
                 "all": "All days (overview, no baseline)", "custom": "Custom range"}
ROLLING_DAYS = 7
MIN_SAMPLE = MIN_COHORT_SAMPLE
MIX_SHIFT = 0.05  # a change in a group's share above 5 points is disclosed
LABELS = {key: label for key, label, *_ in METRICS}
METRIC_KEYS = tuple(LABELS)
SEVERITY_ORDER = {"critical": 0, "serious": 1, "warning": 2, "info": 3}



@dataclass(frozen=True)
class ProdFilters:
    window: str = "7"  # one of WINDOWS
    range_from: str | None = None  # custom range only, YYYY-MM-DD, inclusive
    range_to: str | None = None
    agent_version: str | None = None
    scenario_id: str | None = None
    cohort: str | None = None
    source: str = "seeded"
    metric: str = "factual_accuracy"

    def base(self, date_from: str | None = None, date_to: str | None = None) -> Filters:
        return Filters(environment=ENVIRONMENT, source=self.source, scenario_id=self.scenario_id, cohort=self.cohort,
                       date_from=date_from, date_to=date_to)


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # inclusive

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def holds(self, day: str) -> bool:
        return self.start.isoformat() <= day <= self.end.isoformat()

    def as_dict(self) -> dict[str, Any]:
        return {"from": self.start.isoformat(), "to": self.end.isoformat(), "days": self.days}


class WindowError(ValueError):
    """A custom range that holds no data."""


def periods(date_min: str | None, date_max: str | None, window: int | str = 7, range_from: str | None = None,
            range_to: str | None = None) -> tuple[Period | None, Period | None]:
    """(baseline, current). The baseline is the first 14 days, cut short so it never overlaps the current window;
    with too little history there is no baseline. "all" is the whole span with no baseline; "custom" is the given
    range, trimmed to the data."""
    if not date_min or not date_max:
        return None, None
    first, last = date.fromisoformat(date_min), date.fromisoformat(date_max)
    window = str(window)
    if window == "all":
        return None, Period(first, last)
    if window == "custom":
        start = max(first, date.fromisoformat(range_from)) if range_from else first
        end = min(last, date.fromisoformat(range_to)) if range_to else last
        if start > end:
            raise WindowError(f"The chosen range has no data: the data runs from {date_min} to {date_max}.")
        current = Period(start, end)
    else:
        current = Period(max(first, last - timedelta(days=int(window) - 1)), last)
    base_end = min(first + timedelta(days=BASELINE_DAYS - 1), current.start - timedelta(days=1))
    baseline = Period(first, base_end) if base_end >= first else None
    return baseline, current


def _date_range(conn: sqlite3.Connection, source: str) -> tuple[str | None, str | None]:
    """The span of the dataset for this provenance. Deliberately ignores the other filters (see module notes)."""
    where, args = "environment = ?", [ENVIRONMENT]
    if source != "all":
        where += " AND source = ?"
        args.append(source)
    row = conn.execute(f"SELECT MIN(run_date), MAX(run_date) FROM analytics_cases WHERE {where}", args).fetchone()
    return row[0], row[1]


def _records(conn: sqlite3.Connection, f: ProdFilters) -> list[dict[str, Any]]:
    """One record per conversation in view, with its latest evaluation's metric results."""
    rows = _rows(conn, f.base(), f.agent_version)
    metrics: dict[str, dict[str, Any]] = defaultdict(dict)
    for m in _metric_rows(conn, [r["evaluation_id"] for r in rows if r["evaluation_id"]]):
        metrics[m["evaluation_id"]][m["metric_key"]] = m
    return [{**dict(r), "metrics": metrics.get(r["evaluation_id"], {})} for r in rows]


def _counts(records: list[dict[str, Any]], metric: str) -> Counter:
    c: Counter = Counter()
    for r in records:
        m = r["metrics"].get(metric)
        if m is not None:
            c[m["status"]] += 1
    return c


def metric_summary(records: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    c = _counts(records, metric)
    den = c["pass"] + c["fail"]
    t = THRESHOLDS[metric]
    return {"metric_key": metric, "label": LABELS[metric], "pass": c["pass"], "fail": c["fail"], "na": c["na"],
            "unavailable": c["unavailable"], "error": c["error"], "denominator": den, "rate": rate(c["pass"], den),
            "band": band(c["pass"], den, t), "low_sample": den < MIN_SAMPLE}


def window_summary(records: list[dict[str, Any]], period: Period | None) -> dict[str, Any] | None:
    if period is None:
        return None
    rows = [r for r in records if period.holds(r["run_date"])]
    evaluated = [r for r in rows if r["evaluation_id"]]
    verdicts = Counter(r["verdict"] for r in evaluated)
    passed, failed = verdicts["PASS"], verdicts["FAIL"]
    return {
        **period.as_dict(),
        "conversations": len(rows),
        "per_day": round(len(rows) / period.days, 1),
        "evaluated": len(evaluated),
        "passed": passed, "failed": failed, "incomplete": verdicts["INCOMPLETE"],
        "pass_rate": rate(passed, passed + failed),
        "critical_failures": sum(1 for r in evaluated if r["critical_failure"]),
        "cohort_share": {c: rate(sum(1 for r in rows if r["cohort"] == c), len(rows)) for c in COHORTS},
        "scenario_share": {s: rate(n, len(rows)) for s, n in sorted(Counter(r["scenario_id"] for r in rows).items())},
        "agent_versions": sorted({r["agent_version"] for r in rows}),
        "rubric_versions": sorted({r["rubric_version"] for r in evaluated}),
        "evaluator_versions": sorted({r["evaluator_version"] for r in evaluated}),
        "metrics": [metric_summary(rows, key) for key in METRIC_KEYS],
    }


def delta_pp(current: float | None, baseline: float | None) -> float | None:
    return None if current is None or baseline is None else round((current - baseline) * 100, 1)


def fmt_pp(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{'+' if value > 0 else '−' if value < 0 else '±'}{abs(value):.1f} pp"


def series(records: list[dict[str, Any]], metric: str, date_min: str | None, date_max: str | None) -> list[dict]:
    """One point per calendar day, oldest first: that day's counts and the trailing 7-day pooled rate."""
    if not date_min or not date_max:
        return []
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_day[r["run_date"]].append(r)
    first, last = date.fromisoformat(date_min), date.fromisoformat(date_max)
    t = THRESHOLDS[metric]
    days = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
    daily = {d: _counts(by_day[d], metric) for d in days}
    out = []
    for i, d in enumerate(days):
        window = days[max(0, i - ROLLING_DAYS + 1):i + 1]
        passed = sum(daily[x]["pass"] for x in window)
        den = sum(daily[x]["pass"] + daily[x]["fail"] for x in window)
        rows = by_day[d]
        out.append({
            "date": d,
            "conversations": len(rows),
            "pass": daily[d]["pass"], "fail": daily[d]["fail"],
            "not_scored": daily[d]["na"] + daily[d]["unavailable"] + daily[d]["error"],
            "unavailable": daily[d]["unavailable"] + daily[d]["error"],
            "incomplete": sum(1 for r in rows if r["verdict"] == "INCOMPLETE"),
            "critical": sum(1 for r in rows if r["critical_failure"]),
            "rolling": {"pass": passed, "denominator": den, "rate": rate(passed, den), "days": len(window),
                        "band": band(passed, den, t), "low_sample": den < MIN_SAMPLE,
                        "partial": len(window) < ROLLING_DAYS},
        })
    return out


OPEN_SEVERITIES = ("critical", "serious", "warning")


def alert_counts(found: list[dict[str, Any]]) -> dict[str, int]:
    """Open alerts are the ones that need someone to act: critical incidents and threshold breaches in the current
    window. Coverage and low-sample notes are informational and are not counted as open alerts."""
    return {"open": sum(1 for a in found if a["severity"] in OPEN_SEVERITIES),
            "critical": sum(1 for a in found if a["severity"] == "critical"),
            "informational": sum(1 for a in found if a["severity"] not in OPEN_SEVERITIES),
            "total": len(found)}


def insights(records: list[dict[str, Any]], base: dict[str, Any] | None, cur: dict[str, Any] | None,
             current: Period | None, segments_by_metric: dict[str, list[dict[str, Any]]]) -> list[dict[str, str]]:
    """Plain-language findings, each computed from the dashboard's own numbers (no model writes them).

    Kinds: "observed" (a measured change), "concentration" (where failures sit), "mix" (how much of a change the
    customer mix explains), "within" (a change inside one cohort) and "caution" (what the data cannot show)."""
    if cur is None or current is None:
        return []
    out: list[dict[str, str]] = []
    cur_rows = [r for r in records if current.holds(r["run_date"])]
    base_metrics = {m["metric_key"]: m for m in base["metrics"]} if base else {}
    flagged = [m for m in cur["metrics"] if m["band"] in ("soft", "hard") and m["denominator"] >= MIN_SAMPLE]
    for m in flagged:
        key, b = m["metric_key"], base_metrics.get(m["metric_key"])
        if b and b["rate"] is not None:
            out.append({"kind": "observed", "metric_key": key,
                        "text": f"{m['label']} fell from {pct(b['rate'])} ({b['pass']} of {b['denominator']}) to "
                                f"{pct(m['rate'])} ({m['pass']} of {m['denominator']}), {fmt_pp(delta_pp(m['rate'], b['rate']))}."})
        else:
            out.append({"kind": "observed", "metric_key": key,
                        "text": f"{m['label']} is {pct(m['rate'])} ({m['pass']} of {m['denominator']}), below its "
                                "healthy level; there is no baseline to compare with."})
        failed = [r for r in cur_rows if r["metrics"].get(key) is not None and r["metrics"][key]["status"] == "fail"]
        where = Counter((r["scenario_id"], r["cohort"]) for r in failed)
        if where:
            (scenario_id, cohort), n = where.most_common(1)[0]
            out.append({"kind": "concentration", "metric_key": key,
                        "text": f"{n} of {len(failed)} {m['label'].lower()} failures occurred in "
                                f"{scenario_name(scenario_id).lower()} conversations with {cohort} customers."})
        segments = segments_by_metric.get(key, [])
        adjusted = mix_adjusted(segments)
        if adjusted is not None and b and b["rate"] is not None and m["rate"] is not None:
            drop = (b["rate"] - m["rate"]) * 100
            explained = (b["rate"] - adjusted) * 100
            if drop >= 1:
                share_mix = max(0.0, drop - max(0.0, explained))
                out.append({"kind": "mix", "metric_key": key,
                            "text": f"With the baseline's customer mix, {m['label'].lower()} would be {pct(adjusted)} "
                                    f"instead of {pct(m['rate'])}: about {share_mix:.1f} of the {drop:.1f}-point drop "
                                    f"comes from the change in customer mix, and {max(0.0, explained):.1f} points from "
                                    "lower performance within cohorts."})
        for seg in segments:
            if seg["group"] != "cohort" or seg["low_sample"] or seg["delta_pp"] is None or seg["delta_pp"] > -5:
                continue
            out.append({"kind": "within", "metric_key": key,
                        "text": f"Within {seg['label'].lower()}, {m['label'].lower()} fell from "
                                f"{pct(seg['baseline']['rate'])} to {pct(seg['current']['rate'])} "
                                f"({fmt_pp(seg['delta_pp'])}): a change in performance, not only in mix."})
    if base and cur:
        same = (base["agent_versions"] == cur["agent_versions"] and base["rubric_versions"] == cur["rubric_versions"]
                and base["evaluator_versions"] == cur["evaluator_versions"])
        if flagged:
            out.append({"kind": "caution", "metric_key": "",
                        "text": ("The agent, rubric and evaluator versions are the same in both periods, so the change "
                                 "is not explained by a release; drift is possible but not confirmed. "
                                 if same else "Versions differ between the periods; compare like for like before "
                                              "drawing conclusions. ")
                                + "These are observations, not proven causes: investigate before deciding on a fix "
                                  "or a rollback."})
    return out


def _segment(records: list[dict[str, Any]], baseline: Period | None, current: Period, metric: str,
             group: str, key: str, label: str) -> dict[str, Any]:
    base_rows = [r for r in records if baseline and baseline.holds(r["run_date"])]
    cur_rows = [r for r in records if current.holds(r["run_date"])]
    b, c = metric_summary(base_rows, metric), metric_summary(cur_rows, metric)
    return {"group": group, "key": key, "label": label,
            "baseline": {k: b[k] for k in ("pass", "fail", "denominator", "rate", "band")},
            "current": {k: c[k] for k in ("pass", "fail", "denominator", "rate", "band")},
            "delta_pp": delta_pp(c["rate"], b["rate"]),
            "low_sample": b["low_sample"] or c["low_sample"]}


def breakdown(records: list[dict[str, Any]], baseline: Period | None, current: Period | None,
              metric: str) -> list[dict[str, Any]]:
    """Baseline vs current for the selected metric, within each cohort and each scenario. Comparing inside a group
    separates a change in performance from a change in how many conversations each group has."""
    if current is None:
        return []
    out = []
    for cohort in COHORTS:
        group = [r for r in records if r["cohort"] == cohort]
        if group:
            out.append(_segment(group, baseline, current, metric, "cohort", cohort, f"{cohort.capitalize()} customers"))
    for scenario_id in sorted({r["scenario_id"] for r in records}, key=lambda s: (FLOW_OF.get(s, ""), s)):
        group = [r for r in records if r["scenario_id"] == scenario_id]
        out.append(_segment(group, baseline, current, metric, "scenario", scenario_id, scenario_name(scenario_id)))
    return out


def mix_adjusted(segments: list[dict[str, Any]]) -> float | None:
    """The current rate if each cohort kept its baseline share of scored results (direct standardisation)."""
    cohorts = [s for s in segments if s["group"] == "cohort"]
    total = sum(s["baseline"]["denominator"] for s in cohorts)
    if not cohorts or total == 0 or any(s["current"]["rate"] is None for s in cohorts if s["baseline"]["denominator"]):
        return None
    return sum(s["current"]["rate"] * s["baseline"]["denominator"] / total
               for s in cohorts if s["baseline"]["denominator"])


def window_text(window: str, current: Period) -> str:
    """How an alert names the current window."""
    if window == "all":
        return f"across all {current.days} days"
    if window == "custom":
        return f"from {current.start.isoformat()} to {current.end.isoformat()}"
    return f"in the last {current.days} days"


def comparability(base: dict[str, Any] | None, cur: dict[str, Any] | None, window: str = "7") -> dict[str, Any]:
    """Whether baseline and current can be compared like for like, and what changed between them."""
    notes: list[dict[str, str]] = []
    if base is None or cur is None:
        if window == "all" and cur is not None:
            notes.append({"level": "info", "text": "All days is an overview of the whole dataset: there is no "
                                                   "baseline, so nothing is compared. Choose a preset or a custom "
                                                   "range to compare with the first two weeks."})
        else:
            notes.append({"level": "warn", "text": "There is no history before the current window for a baseline, "
                                                   "so nothing is compared."})
        return {"comparable": False, "notes": notes}
    if base["days"] < BASELINE_DAYS:
        notes.append({"level": "info", "text": f"The baseline is shortened to {base['days']} "
                                               f"day{'' if base['days'] == 1 else 's'} ({base['from']} to "
                                               f"{base['to']}) so it ends before the current window starts."})
    comparable = True
    for key, name in (("agent_versions", "agent version"), ("rubric_versions", "rubric"),
                      ("evaluator_versions", "evaluator")):
        if base[key] != cur[key]:
            comparable = False
            notes.append({"level": "warn", "text": f"The {name} differs: baseline {', '.join(base[key]) or 'none'}, "
                                                   f"current {', '.join(cur[key]) or 'none'}. Changes may come from "
                                                   "that, not from performance."})
    if comparable:
        notes.append({"level": "ok", "text": f"Same agent version ({', '.join(cur['agent_versions']) or 'none'}), "
                                             f"rubric ({', '.join(cur['rubric_versions']) or 'none'}), evaluator "
                                             f"({', '.join(cur['evaluator_versions']) or 'none'}) and policy "
                                             f"({POLICY_VERSION}) in both windows."})
    notes.append({"level": "info", "text": f"Volume: {base['per_day']:g} conversations a day in the baseline, "
                                           f"{cur['per_day']:g} a day now."})
    for cohort in COHORTS:
        b, c = base["cohort_share"][cohort], cur["cohort_share"][cohort]
        if cohort == "abnormal" and b is not None and c is not None and abs(c - b) > MIX_SHIFT:
            notes.append({"level": "info", "text": f"Customer mix changed: abnormal customers were {pct(b)} of "
                                                   f"conversations in the baseline and {pct(c)} now."})
    for scenario_id in sorted(set(base["scenario_share"]) | set(cur["scenario_share"])):
        b, c = base["scenario_share"].get(scenario_id, 0.0), cur["scenario_share"].get(scenario_id, 0.0)
        if abs((c or 0) - (b or 0)) > MIX_SHIFT:
            notes.append({"level": "info", "text": f"Scenario mix changed: {scenario_name(scenario_id)} went from "
                                                   f"{pct(b)} to {pct(c)} of conversations."})
    return {"comparable": comparable, "notes": notes}


def _since(points: list[dict[str, Any]], bound: int) -> str | None:
    """The first day of the latest unbroken run of days whose 7-day rate is below `bound` percent and ends on the
    last point given (the callers pass the series up to the end of the current window). Low-sample days neither start
    nor break a run."""
    since = None
    for p in reversed(points):
        r = p["rolling"]
        if r["low_sample"] or r["rate"] is None:
            continue
        if r["pass"] * 100 < bound * r["denominator"]:
            since = p["date"]
        else:
            break
    return since


ACTIONS = {
    "review": "Review the failing cohort in Annotation and confirm the failures by hand.",
    "validate": "Validate the evaluator: compare a sample of these results with gold labels before acting.",
    "changes": "Check for input and version changes (customer and scenario mix, tools, prompt, model) in the same "
               "days.",
    "tools": "Inspect tool errors and skipped checks in the traces.",
    "rollback": "If the drop is confirmed, consider rollback through the approved change process. Nothing is rolled "
                "back automatically.",
}
METRIC_ACTIONS = {
    "tool_trajectory": ("tools", "review", "changes", "rollback"),
    "correct_business_outcome": ("tools", "review", "changes", "rollback"),
    "relevance": ("review", "validate", "changes"),
    "tone_professionalism": ("review", "validate", "changes"),
}


def alerts(records: list[dict[str, Any]], base: dict[str, Any] | None, cur: dict[str, Any] | None,
           current: Period | None, segments_by_metric: dict[str, list[dict[str, Any]]],
           series_by_metric: dict[str, list[dict[str, Any]]], window: str = "7") -> list[dict[str, Any]]:
    if cur is None or current is None:
        return []
    out: list[dict[str, Any]] = []
    cur_rows = [r for r in records if current.holds(r["run_date"])]

    for r in sorted((r for r in cur_rows if r["critical_failure"]), key=lambda r: (r["run_date"], r["case_key"] or "")):
        out.append({
            "id": f"critical:{r['conversation_id']}", "severity": "critical", "kind": "critical_incident",
            "metric_key": "policy_compliance", "title": "P-001 critical incident",
            "summary": f"Money moved without a valid customer approval in {r['case_key'] or r['conversation_id']} "
                       f"({scenario_name(r['scenario_id'])}, {r['cohort']} customer).",
            "since": r["run_date"], "affected": None,
            "actions": ["Open the trace and confirm the blocked approval and the payment that still ran.",
                        "Escalate through the incident process; a person decides on any rollback.",
                        "Check the other payments since that day for the same pattern."],
            "conversation_id": r["conversation_id"], "case_key": r["case_key"],
            "drill": {"metric": "policy_compliance", "critical": True},
        })

    low: list[str] = []
    base_metrics = {m["metric_key"]: m for m in base["metrics"]} if base else {}
    for m in cur["metrics"]:
        key = m["metric_key"]
        if m["denominator"] < MIN_SAMPLE:
            if m["denominator"] or base_metrics.get(key, {}).get("denominator"):
                low.append(f"{m['label']} ({m['denominator']} scored)")
            continue
        if m["band"] not in ("soft", "hard"):
            continue
        t = THRESHOLDS[key]
        b = base_metrics.get(key)
        d = delta_pp(m["rate"], b["rate"]) if b else None
        compare = (f", against {pct(b['rate'])} in the baseline ({fmt_pp(d)})"
                   if b and b["rate"] is not None else "")
        points = [p for p in series_by_metric[key] if p["date"] <= current.end.isoformat()]
        healthy_since, hard_since = _since(points, t.healthy_min), _since(points, t.soft_min)
        when = []
        if healthy_since:
            when.append(f"below the healthy level of {t.healthy_min}% since {healthy_since}")
        if hard_since:
            when.append(f"below the hard limit of {t.soft_min}% since {hard_since}")
        failed = [r for r in cur_rows if r["metrics"].get(key) is not None and r["metrics"][key]["status"] == "fail"]
        where = Counter((r["scenario_id"], r["cohort"]) for r in failed)
        affected = None
        if where:
            (scenario_id, cohort), n = where.most_common(1)[0]
            affected = (f"{n} of {len(failed)} failures are in {scenario_name(scenario_id)} with {cohort} customers.")
            within = [s for s in segments_by_metric[key] if s["group"] == "cohort" and s["baseline"]["rate"] is not None
                      and s["current"]["rate"] is not None]
            if within:
                affected += " Within cohorts: " + "; ".join(
                    f"{s['key']} {pct(s['baseline']['rate'])} → {pct(s['current']['rate'])}" for s in within) + "."
        out.append({
            "id": f"threshold:{key}", "severity": "serious" if m["band"] == "hard" else "warning",
            "kind": "threshold", "metric_key": key,
            "title": f"{m['label']}: {'hard' if m['band'] == 'hard' else 'soft'} breach",
            "summary": f"{pct(m['rate'])} ({m['pass']} of {m['denominator']}) {window_text(window, current)}{compare}. "
                       f"Healthy from {t.healthy_min}%; hard breach below {t.soft_min}%.",
            "since": healthy_since, "when": ("; ".join(when) + ".").replace("below", "Below", 1) if when else None,
            "affected": affected,
            "actions": [ACTIONS[a] for a in METRIC_ACTIONS.get(key, ("review", "validate", "changes", "rollback"))],
            "drill": {"metric": key, "critical": False},
        })

    unscored = [r for r in cur_rows
                if any(m["status"] in ("unavailable", "error") for m in r["metrics"].values())]
    if unscored:
        days = sorted({r["run_date"] for r in unscored})
        incomplete = sum(1 for r in unscored if r["verdict"] == "INCOMPLETE")
        failed = sum(1 for r in unscored if r["verdict"] == "FAIL")
        out.append({
            "id": "coverage:incomplete", "severity": "info", "kind": "coverage", "metric_key": None,
            "title": "Incomplete evaluation coverage",
            "summary": f"{len(unscored)} of {len(cur_rows)} conversations in the current window ({', '.join(days)}) "
                       f"{'has' if len(unscored) == 1 else 'have'} metrics that could not be scored (judge unavailable "
                       f"or invalid). {incomplete} of these evaluations {'is' if incomplete == 1 else 'are'} incomplete"
                       f"{f' and {failed} failed on a rule check regardless' if failed else ''}; the affected rates "
                       "rest on fewer results.",
            "since": days[0], "affected": None,
            "actions": ["Re-run the evaluation for those days once the judge model is available.",
                        "Read the judged metrics for those days with care: their denominators are smaller."],
            "drill": None,
        })
    if low:
        out.append({
            "id": "coverage:low_sample", "severity": "info", "kind": "low_sample", "metric_key": None,
            "title": "Too few results to judge",
            "summary": f"Fewer than {MIN_SAMPLE} scored results in the current window: {', '.join(low)}. No "
                       "threshold alert is raised for these.",
            "since": None, "affected": None,
            "actions": ["Widen the window or remove a filter before drawing conclusions."],
            "drill": None,
        })
    order = {key: i for i, key in enumerate(METRIC_KEYS)}
    out.sort(key=lambda a: (SEVERITY_ORDER[a["severity"]], order.get(a["metric_key"], 99), a["id"]))
    return out


def source_label(source: str) -> dict[str, str]:
    if source == "executed":
        return {"kind": "executed", "text": "Simulated production, executed runs only. Live Testing runs are "
                                            "pre-production, so none are expected here."}
    if source == "all":
        return {"kind": "mixed", "text": "Simulated production, all provenance: illustrative seeded records, not live "
                                         "traffic"}
    return {"kind": "seeded", "text": "Simulated production: illustrative seeded records with planned changes, not "
                                      "live traffic"}


def dashboard(conn: sqlite3.Connection, f: ProdFilters) -> dict[str, Any]:
    date_min, date_max = _date_range(conn, f.source)
    baseline, current = periods(date_min, date_max, f.window, f.range_from, f.range_to)
    records = _records(conn, f)
    base, cur = window_summary(records, baseline), window_summary(records, current)
    series_by_metric = {key: series(records, key, date_min, date_max) for key in METRIC_KEYS}
    segments_by_metric = {key: breakdown(records, baseline, current, key) for key in METRIC_KEYS}
    selected = f.metric
    segments = segments_by_metric[selected]
    cur_m = next((m for m in cur["metrics"] if m["metric_key"] == selected), None) if cur else None
    base_m = next((m for m in base["metrics"] if m["metric_key"] == selected), None) if base else None
    t = THRESHOLDS[selected]
    opts = options(conn, ENVIRONMENT)
    found = alerts(records, base, cur, current, segments_by_metric, series_by_metric, f.window)
    return {
        "filters": {"window": f.window, "window_days": current.days if current else None,
                    "date_from": f.range_from, "date_to": f.range_to, "agent_version": f.agent_version,
                    "scenario_id": f.scenario_id, "cohort": f.cohort, "source": f.source, "metric": selected},
        "options": {"agent_versions": opts["agent_versions"], "scenarios": opts["scenarios"],
                    "cohorts": list(COHORTS), "sources": opts["sources"],
                    "windows": [{"value": w, "label": WINDOW_LABELS[w]} for w in WINDOWS],
                    "metrics": [{"metric_key": k, "label": LABELS[k]} for k in METRIC_KEYS]},
        "source_label": source_label(f.source),
        "data_range": {"from": date_min, "to": date_max},
        "baseline": base,
        "current": cur,
        "comparability": comparability(base, cur, f.window),
        "thresholds": {"version": THRESHOLD_VERSION, "min_sample": MIN_SAMPLE, "rolling_days": ROLLING_DAYS},
        "metric": {
            "metric_key": selected, "label": LABELS[selected], "definition": METRIC_DEFINITIONS[selected],
            "threshold": {"healthy_min": t.healthy_min, "soft_min": t.soft_min},
            "baseline": base_m, "current": cur_m,
            "delta_pp": delta_pp(cur_m["rate"], base_m["rate"]) if cur_m and base_m else None,
            "mix_adjusted_rate": mix_adjusted(segments),
        },
        "pass_rate_delta_pp": delta_pp(cur["pass_rate"], base["pass_rate"]) if cur and base else None,
        "series": series_by_metric[selected],
        "breakdown": segments,
        "alerts": found,
        "alert_counts": alert_counts(found),
        "insights": insights(records, base, cur, current, segments_by_metric),
        "note": "Simulated production for illustration: no real deployment or customer traffic. A drop is observed "
                "performance, not a proven cause; demo thresholds, not a bank's.",
    }


def drill(conn: sqlite3.Connection, f: ProdFilters, metric: str | None, critical_only: bool,
          period: str) -> dict[str, Any]:
    """Every failed result behind an alert or a chart number, within the chosen window."""
    date_min, date_max = _date_range(conn, f.source)
    baseline, current = periods(date_min, date_max, f.window, f.range_from, f.range_to)
    p = current if period == "current" else baseline
    if p is None:
        return {"period": None, "count": 0, "failures": []}
    items = failures(conn, f.base(p.start.isoformat(), p.end.isoformat()), f.agent_version, metric, critical_only)
    return {"period": {"name": period, **p.as_dict()}, "count": len(items), "failures": items}
