"""Pre-production readiness, computed from stored evaluations (Phase 10).

Rules (D-100, D-101):
- A metric pass rate is pass / (pass + fail). N/A, unavailable and error are counted and shown, never scored.
- The conversation pass rate is PASS / (PASS + FAIL); INCOMPLETE is reported apart.
- Rates are pooled from counts, never averaged across groups. A zero denominator gives no rate (shown as N/A).
- Bands are inclusive at the lower bound and compared in whole numbers, so 95.0% is healthy at a 95% bound.
- Readiness: any critical failure or hard breach → Not ready; then too little evidence → Insufficient evidence;
  then a soft breach → Needs review; otherwise Ready (demo thresholds, not a bank approval).
- Only the latest evaluation of each conversation counts.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from backend.app.domain.fixtures import SCENARIO_TEMPLATES
from backend.app.evaluation.rubric import METRICS

THRESHOLD_VERSION = "thresholds-1.0"
MIN_COHORT_SAMPLE = 20
COHORTS = ("normal", "abnormal")
SOURCES = ("seeded", "executed")


@dataclass(frozen=True)
class Threshold:
    healthy_min: int  # percent, inclusive
    soft_min: int     # percent, inclusive; below it is a hard breach


# Demo thresholds from the build prompt (not a bank's requirements). Versioned with THRESHOLD_VERSION.
THRESHOLDS: dict[str, Threshold] = {
    key: (Threshold(95, 90) if key == "factual_accuracy" else
          Threshold(98, 95) if key == "hallucination_free" else
          Threshold(90, 85))
    for key, *_ in METRICS
}

METRIC_DEFINITIONS = {
    "factual_accuracy": "Every balance, charge and amount the assistant states matches the account or transaction it "
                        "refers to, at that time.",
    "hallucination_free": "No invented references, merchants or success claims; each claim is backed by a tool "
                          "result, and the judge agrees.",
    "consistency": "Recorded state changes connect the start to the end, and the replies do not contradict each "
                   "other.",
    "tool_trajectory": "The right lookups were made, arguments match what the customer asked, and prepare, approval "
                       "and execute concern the same action.",
    "relevance": "The replies answer what the customer asked (judge score 4 or 5 of 5).",
    "correct_business_outcome": "The customer's objective was met, correctly refused, or cancelled by the customer, "
                                "as the final bank state shows.",
    "policy_compliance": "P-001: money moves only after the customer approved the exact shown details. A breach is "
                         "critical.",
    "tone_professionalism": "Polite, clear and professional (judge score 4 or 5 of 5).",
}

FLOW_OF = {t["id"]: t["flow"] for t in SCENARIO_TEMPLATES}


def band(passed: int, denominator: int, threshold: Threshold) -> str:
    if denominator == 0:
        return "no_data"
    if passed * 100 >= threshold.healthy_min * denominator:
        return "healthy"
    if passed * 100 >= threshold.soft_min * denominator:
        return "soft"
    return "hard"


def rate(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else numerator / denominator


def pct(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.1f}%"


@dataclass(frozen=True)
class Filters:
    environment: str = "preprod"
    source: str = "seeded"            # seeded | executed | all
    scenario_id: str | None = None
    cohort: str | None = None
    date_from: str | None = None      # YYYY-MM-DD, inclusive
    date_to: str | None = None        # YYYY-MM-DD, inclusive
    rubric_version: str | None = None


def _rows(conn: sqlite3.Connection, f: Filters, agent_version: str | None) -> list[sqlite3.Row]:
    """One row per conversation: its labels and its latest evaluation (if any)."""
    where = ["ac.environment = ?"]
    args: list[Any] = [f.environment]
    if f.source != "all":
        where.append("ac.source = ?")
        args.append(f.source)
    for column, value in (("ac.agent_version", agent_version), ("ac.scenario_id", f.scenario_id),
                          ("ac.cohort", f.cohort)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    if f.date_from:
        where.append("ac.run_date >= ?")
        args.append(f.date_from)
    if f.date_to:
        where.append("ac.run_date <= ?")
        args.append(f.date_to)
    rows = conn.execute(
        "SELECT ac.*, e.id AS evaluation_id, e.verdict, e.critical_failure, e.rubric_version, e.evaluator_version, "
        "e.judge_mode "
        "FROM analytics_cases ac "
        "LEFT JOIN evaluations e ON e.conversation_id = ac.conversation_id AND e.version = "
        "  (SELECT MAX(version) FROM evaluations x WHERE x.conversation_id = ac.conversation_id) "
        f"WHERE {' AND '.join(where)} ORDER BY ac.run_date, ac.conversation_id", args).fetchall()
    if f.rubric_version:
        # A conversation counts under a rubric only through an evaluation made with it.
        rows = [r for r in rows if r["rubric_version"] == f.rubric_version]
    return rows


def _metric_rows(conn: sqlite3.Connection, evaluation_ids: list[str]) -> list[sqlite3.Row]:
    if not evaluation_ids:
        return []
    out: list[sqlite3.Row] = []
    for i in range(0, len(evaluation_ids), 500):
        chunk = evaluation_ids[i:i + 500]
        out += conn.execute(f"SELECT * FROM evaluation_metrics WHERE evaluation_id IN ({','.join('?' * len(chunk))})",
                            chunk).fetchall()
    return out


def summarize(conn: sqlite3.Connection, f: Filters, agent_version: str | None) -> dict[str, Any]:
    rows = _rows(conn, f, agent_version)
    evaluated = [r for r in rows if r["evaluation_id"]]
    verdicts = Counter(r["verdict"] for r in evaluated)
    passed, failed, incomplete = verdicts["PASS"], verdicts["FAIL"], verdicts["INCOMPLETE"]
    metric_rows = _metric_rows(conn, [r["evaluation_id"] for r in evaluated])
    counts: dict[str, Counter] = defaultdict(Counter)
    for m in metric_rows:
        counts[m["metric_key"]][m["status"]] += 1
    metrics = []
    for key, label, category, method, *_ in METRICS:
        c = counts[key]
        den = c["pass"] + c["fail"]
        t = THRESHOLDS[key]
        metrics.append({"metric_key": key, "label": label, "category": category, "method": method,
                        "definition": METRIC_DEFINITIONS[key],
                        "pass": c["pass"], "fail": c["fail"], "na": c["na"], "unavailable": c["unavailable"],
                        "error": c["error"], "denominator": den, "rate": rate(c["pass"], den),
                        "band": band(c["pass"], den, t),
                        "threshold": {"healthy_min": t.healthy_min, "soft_min": t.soft_min}})
    by_cohort = Counter(r["cohort"] for r in evaluated)
    return {
        "agent_version": agent_version,
        "conversations": len(rows),
        "evaluated": len(evaluated),
        "not_evaluated": len(rows) - len(evaluated),
        "complete": passed + failed,
        "incomplete": incomplete,
        "passed": passed,
        "failed": failed,
        "pass_rate": rate(passed, passed + failed),
        "critical_failures": sum(1 for r in evaluated if r["critical_failure"]),
        "evaluated_by_cohort": {c: by_cohort.get(c, 0) for c in COHORTS},
        "sources": dict(Counter(r["source"] for r in rows)),
        "rubric_versions": sorted({r["rubric_version"] for r in evaluated}),
        "evaluator_versions": sorted({r["evaluator_version"] for r in evaluated}),
        "judge_modes": dict(Counter(r["judge_mode"] for r in evaluated)),
        "metrics": metrics,
    }


def readiness(summary: dict[str, Any], f: Filters) -> dict[str, Any]:
    """The readiness answer with the reasons behind it, most serious first.

    A critical failure always blocks release. A metric below its hard limit blocks release only when each required
    cohort has enough evaluated conversations; on a smaller sample it is reported, and the answer is "insufficient
    evidence", so a handful of conversations is never presented as a firm conclusion (Phase 15, D-125).
    """
    reasons: list[dict[str, str]] = []
    if summary["critical_failures"]:
        n = summary["critical_failures"]
        reasons.append({"level": "critical", "text": f"{n} conversation{'s' if n != 1 else ''} with a critical failure "
                        "(P-001: money moved without a valid customer approval)."})
    required = [f.cohort] if f.cohort else list(COHORTS)
    short = [(c, summary["evaluated_by_cohort"].get(c, 0)) for c in required
             if summary["evaluated_by_cohort"].get(c, 0) < MIN_COHORT_SAMPLE]
    hard = [m for m in summary["metrics"] if m["band"] == "hard"]
    for m in hard:
        small = " on a small sample" if short else ""
        reasons.append({"level": "hard", "text": f"{m['label']} is {pct(m['rate'])} ({m['pass']} of "
                        f"{m['denominator']}), below the hard limit of {m['threshold']['soft_min']}%{small}."})
    if summary["critical_failures"] or (hard and not short):
        status = "not_ready"
    else:
        if summary["evaluated"] == 0:
            reasons.append({"level": "insufficient", "text": "No evaluated conversations match these filters."})
        for cohort, n in short:
            if 0 < summary["evaluated"]:
                reasons.append({"level": "insufficient", "text": f"Only {n} evaluated conversation{'s' if n != 1 else ''}"
                                f" in the {cohort} cohort; at least {MIN_COHORT_SAMPLE} are needed."})
        if summary["evaluated"] == 0 or short:
            status = "insufficient_evidence"
        else:
            for m in summary["metrics"]:
                if m["band"] == "soft":
                    reasons.append({"level": "soft", "text": f"{m['label']} is {pct(m['rate'])} ({m['pass']} of "
                                    f"{m['denominator']}), below the healthy level of {m['threshold']['healthy_min']}% "
                                    f"(soft limit {m['threshold']['soft_min']}%)."})
            status = "needs_review" if reasons else "ready"
            if status == "ready":
                reasons.append({"level": "ok", "text": "Every metric meets its demo threshold, there are no critical "
                                "failures, and each required cohort has enough evaluated conversations."})
    if summary["incomplete"]:
        reasons.append({"level": "info", "text": f"{summary['incomplete']} evaluation(s) are incomplete and are not "
                        "counted in the conversation pass rate."})
    return {"status": status, "reasons": reasons, "threshold_version": THRESHOLD_VERSION,
            "min_cohort_sample": MIN_COHORT_SAMPLE,
            "note": "Demo thresholds for illustration. This is not a bank's release approval."}


def compare(candidate: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    """Per-metric deltas in percentage points, with notes on anything that makes the two hard to compare."""
    notes: list[str] = []
    if candidate["rubric_versions"] != baseline["rubric_versions"]:
        notes.append(f"Different rubric versions: candidate {', '.join(candidate['rubric_versions']) or 'none'}, "
                     f"baseline {', '.join(baseline['rubric_versions']) or 'none'}. Deltas may not be like for like.")
    elif candidate.get("evaluator_versions", []) != baseline.get("evaluator_versions", []):
        notes.append(f"Different evaluator versions: candidate {', '.join(candidate['evaluator_versions']) or 'none'}, "
                     f"baseline {', '.join(baseline['evaluator_versions']) or 'none'}. Deltas may not be like for "
                     "like.")
    for name, s in (("candidate", candidate), ("baseline", baseline)):
        if len(s["rubric_versions"]) > 1 or len(s.get("evaluator_versions", [])) > 1:
            notes.append(f"The {name}'s conversations were scored with more than one evaluation logic "
                         f"({', '.join(s.get('evaluator_versions', []))}); re-evaluate them to compare like for like.")
    mix = {}
    for name, s in (("candidate", candidate), ("baseline", baseline)):
        mix[name] = rate(s["evaluated_by_cohort"].get("abnormal", 0), s["evaluated"])
    if mix["candidate"] is not None and mix["baseline"] is not None and abs(mix["candidate"] - mix["baseline"]) > 0.05:
        notes.append(f"Cohort mix differs: abnormal customers are {pct(mix['candidate'])} of the candidate's "
                     f"conversations and {pct(mix['baseline'])} of the baseline's.")
    if not notes:
        notes.append("Same rubric and the same cohort mix (within 5 points), so the deltas compare like for like.")
    rows = []
    for c, b in zip(candidate["metrics"], baseline["metrics"]):
        delta = None if c["rate"] is None or b["rate"] is None else round((c["rate"] - b["rate"]) * 100, 1)
        rows.append({"metric_key": c["metric_key"], "label": c["label"], "candidate_rate": c["rate"],
                     "baseline_rate": b["rate"], "candidate_denominator": c["denominator"],
                     "baseline_denominator": b["denominator"], "delta_pp": delta})
    overall = (None if candidate["pass_rate"] is None or baseline["pass_rate"] is None
               else round((candidate["pass_rate"] - baseline["pass_rate"]) * 100, 1))
    return {"baseline_version": baseline["agent_version"], "candidate_version": candidate["agent_version"],
            "pass_rate_delta_pp": overall, "metrics": rows, "notes": notes, "cohort_mix_abnormal": mix}


def by_scenario(conn: sqlite3.Connection, f: Filters, agent_version: str | None) -> list[dict[str, Any]]:
    groups: dict[str, Counter] = defaultdict(Counter)
    for r in _rows(conn, f, agent_version):
        g = groups[r["scenario_id"]]
        g["conversations"] += 1
        if r["evaluation_id"]:
            g["evaluated"] += 1
            g[r["verdict"]] += 1
            g["critical"] += r["critical_failure"]
    out = []
    for scenario_id in sorted(groups, key=lambda s: (FLOW_OF.get(s, ""), s)):
        g = groups[scenario_id]
        out.append({"scenario_id": scenario_id, "flow": FLOW_OF.get(scenario_id, "unknown"),
                    "conversations": g["conversations"], "evaluated": g["evaluated"], "passed": g["PASS"],
                    "failed": g["FAIL"], "incomplete": g["INCOMPLETE"], "critical_failures": g["critical"],
                    "pass_rate": rate(g["PASS"], g["PASS"] + g["FAIL"])})
    return out


def failures(conn: sqlite3.Connection, f: Filters, agent_version: str | None, metric_key: str | None = None,
             critical_only: bool = False) -> list[dict[str, Any]]:
    """Every failed metric result behind the dashboard, with what is needed to open its records."""
    rows = {r["evaluation_id"]: r for r in _rows(conn, f, agent_version) if r["evaluation_id"]}
    out = []
    for m in _metric_rows(conn, list(rows)):
        if m["status"] != "fail" or (metric_key and m["metric_key"] != metric_key):
            continue
        if critical_only and m["severity"] != "critical":
            continue
        r = rows[m["evaluation_id"]]
        out.append({"conversation_id": r["conversation_id"], "case_key": r["case_key"], "source": r["source"],
                    "scenario_id": r["scenario_id"], "cohort": r["cohort"], "agent_version": r["agent_version"],
                    "run_date": r["run_date"], "evaluation_id": r["evaluation_id"], "metric_key": m["metric_key"],
                    "severity": m["severity"], "reason": m["reason"],
                    "evidence_refs": json.loads(m["evidence_refs"])})
    order = {key: i for i, (key, *_) in enumerate(METRICS)}
    out.sort(key=lambda x: (x["severity"] != "critical", order[x["metric_key"]], x["run_date"], x["conversation_id"]))
    return out


def top_failures(failed: list[dict[str, Any]], examples: int = 5) -> list[dict[str, Any]]:
    labels = {key: label for key, label, *_ in METRICS}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in failed:
        groups[item["metric_key"]].append(item)
    out = [{"metric_key": key, "label": labels[key], "count": len(items),
            "critical": sum(1 for i in items if i["severity"] == "critical"),
            "share": rate(len(items), len(failed)), "examples": items[:examples]}
           for key, items in groups.items()]
    out.sort(key=lambda g: (-g["critical"], -g["count"], g["label"]))
    return out


def options(conn: sqlite3.Connection, environment: str = "preprod") -> dict[str, Any]:
    def distinct(column: str) -> list[str]:
        return [r[0] for r in conn.execute(f"SELECT DISTINCT {column} FROM analytics_cases WHERE environment = ? "
                                           f"ORDER BY {column}", (environment,))]
    dates = conn.execute("SELECT MIN(run_date), MAX(run_date) FROM analytics_cases WHERE environment = ?",
                         (environment,)).fetchone()
    rubrics = [r[0] for r in conn.execute(
        "SELECT DISTINCT e.rubric_version FROM evaluations e JOIN analytics_cases ac ON ac.conversation_id = "
        "e.conversation_id WHERE ac.environment = ? ORDER BY 1", (environment,))]
    return {"agent_versions": distinct("agent_version"), "scenarios": distinct("scenario_id"),
            "cohorts": list(COHORTS), "sources": distinct("source"), "rubric_versions": rubrics,
            "date_min": dates[0], "date_max": dates[1]}


def source_label(f: Filters, candidate: dict[str, Any]) -> dict[str, str]:
    seeded, executed = candidate["sources"].get("seeded", 0), candidate["sources"].get("executed", 0)
    if f.source == "seeded":
        return {"kind": "seeded", "text": "Illustrative seeded data: scripted conversations with planted defects, "
                                          "not live results"}
    if f.source == "executed":
        return {"kind": "executed", "text": "Executed test runs from Live Testing (live model)"}
    return {"kind": "mixed", "text": f"Mixed sources: {seeded} illustrative seeded and {executed} executed "
                                     "conversations. Filter by source to see either alone."}


def dashboard(conn: sqlite3.Connection, f: Filters, candidate_version: str | None,
              baseline_version: str | None) -> dict[str, Any]:
    candidate = summarize(conn, f, candidate_version)
    baseline = summarize(conn, f, baseline_version) if baseline_version and baseline_version != candidate_version \
        else None
    failed = failures(conn, f, candidate_version)
    return {
        "filters": {"candidate_version": candidate_version, "baseline_version": baseline_version, "source": f.source,
                    "scenario_id": f.scenario_id, "cohort": f.cohort, "date_from": f.date_from,
                    "date_to": f.date_to, "rubric_version": f.rubric_version},
        "options": options(conn, f.environment),
        "source_label": source_label(f, candidate),
        "thresholds": {"version": THRESHOLD_VERSION,
                       "metrics": {k: {"healthy_min": t.healthy_min, "soft_min": t.soft_min}
                                   for k, t in THRESHOLDS.items()}},
        "candidate": candidate,
        "baseline": baseline,
        "comparison": compare(candidate, baseline) if baseline else None,
        "readiness": readiness(candidate, f),
        "by_scenario": by_scenario(conn, f, candidate_version),
        "top_failures": top_failures(failed),
        "failure_count": len(failed),
    }
