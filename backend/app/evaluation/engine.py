"""Hybrid evaluation engine: rules for objective checks, a judge for semantic ones, one auditable verdict.

Verdict (no averaging can hide a critical failure):
- FAIL if any policy critical failure occurred;
- otherwise FAIL if any mandatory metric failed;
- otherwise INCOMPLETE if any applicable metric is unavailable or errored;
- otherwise PASS only when every applicable metric passed.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.domain.consent import utc_now

from .evidence import build_evidence
from .judge import JudgeProvider, JudgeResult, run_judge
from .rubric import EVALUATOR_VERSION, HYBRID, JUDGE_KEYS, JUDGE_ONLY, METRICS, RULE_ONLY, RUBRIC_VERSION
from .rules import (
    RuleResult,
    consistency_rules,
    correct_business_outcome,
    factual_accuracy,
    hallucination_rules,
    policy_compliance,
    tool_trajectory,
)

_JUDGE_TO_ENGINE = {"pass": "pass", "fail": "fail", "not_applicable": "na", "unavailable": "unavailable",
                    "error": "error"}


def run_rules(bundle: dict[str, Any], expectation: dict[str, Any]) -> dict[str, RuleResult]:
    return {
        "factual_accuracy": factual_accuracy(bundle),
        "hallucination_free": hallucination_rules(bundle),
        "consistency": consistency_rules(bundle),
        "tool_trajectory": tool_trajectory(bundle, expectation),
        "correct_business_outcome": correct_business_outcome(bundle, expectation),
        "policy_compliance": policy_compliance(bundle),
    }


def _combine(rule: RuleResult, judged: JudgeResult) -> tuple[str, str, tuple[str, ...], str]:
    """Hybrid metric: a rule failure is definitive; a missing judge can never produce a pass."""
    if rule.status in ("fail", "unavailable"):
        return rule.status, rule.reason, rule.evidence_refs, rule.severity
    status = _JUDGE_TO_ENGINE[judged.status]
    if status == "fail":
        severity = judged.severity if judged.severity != "none" else "major"
        return "fail", judged.reason, judged.evidence_refs, severity
    if status in ("unavailable", "error"):
        return status, f"Rule check passed, but the semantic check gave no result. {judged.reason}", \
            rule.evidence_refs, "none"
    if status == "na":
        return rule.status, rule.reason, rule.evidence_refs, rule.severity
    refs = tuple(sorted(set(rule.evidence_refs) | set(judged.evidence_refs)))
    return "pass", f"{rule.reason} Semantic check: {judged.reason}", refs, "none"


def assemble(rules: dict[str, RuleResult], judged: dict[str, JudgeResult]) -> list[dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    for key, label, category, method in METRICS:
        score: int | None = None
        if key in JUDGE_ONLY:
            j = judged[key]
            status, reason, refs, severity = _JUDGE_TO_ENGINE[j.status], j.reason, j.evidence_refs, j.severity
            score = j.score
        elif key in RULE_ONLY:
            r = rules[key]
            status, reason, refs, severity = r.status, r.reason, r.evidence_refs, r.severity
        else:
            assert key in HYBRID
            status, reason, refs, severity = _combine(rules[key], judged[key])
        metrics.append({"metric_key": key, "label": label, "category": category, "method": method,
                        "status": status, "score": score, "reason": reason, "evidence_refs": list(refs),
                        "severity": severity})
    return metrics


def decide(metrics: list[dict[str, Any]]) -> tuple[str, bool]:
    critical = any(m["severity"] == "critical" and m["status"] == "fail" for m in metrics)
    statuses = [m["status"] for m in metrics]
    if critical:
        return "FAIL", True
    if "fail" in statuses:
        return "FAIL", False
    if any(s in ("unavailable", "error") for s in statuses):
        return "INCOMPLETE", False
    if "pass" in statuses:
        return "PASS", False
    return "INCOMPLETE", False


def illustrative_pass_rate(metrics: list[dict[str, Any]]) -> float | None:
    """Labelled illustration only. It is never the verdict and never hides a failure."""
    scored = [m["status"] for m in metrics if m["status"] in ("pass", "fail")]
    if not scored:
        return None
    return round(scored.count("pass") / len(scored), 3)


def evaluate(conn: sqlite3.Connection, conv_id: str, judge: JudgeProvider | None,
             clock: Callable[[], datetime] = utc_now) -> dict[str, Any]:
    evidence = build_evidence(conn, conv_id)
    bundle = evidence["bundle"]
    rules = run_rules(bundle, evidence["expectation"])
    known_ids = {m["message_id"] for m in bundle["messages"]} | {e["event_id"] for e in bundle["events"]}
    judged = run_judge(judge, bundle, JUDGE_KEYS, known_ids)
    metrics = assemble(rules, judged)
    verdict, critical = decide(metrics)
    judge_mode = judge.runtime_mode if judge is not None else "unavailable"
    return _persist(conn, conv_id, evidence, metrics, verdict, critical, judge_mode,
                    illustrative_pass_rate(metrics), clock)


def _persist(conn: sqlite3.Connection, conv_id: str, evidence: dict[str, Any], metrics: list[dict[str, Any]],
             verdict: str, critical: bool, judge_mode: str, rate: float | None,
             clock: Callable[[], datetime]) -> dict[str, Any]:
    eval_id = f"EVAL-{uuid.uuid4().hex[:12].upper()}"
    now = clock().isoformat()
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = conn.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM evaluations WHERE conversation_id = ?", (conv_id,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO evaluations (id, conversation_id, version, evaluator_version, rubric_version, input_hash, "
            "verdict, critical_failure, judge_mode, illustrative_pass_rate, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (eval_id, conv_id, version, EVALUATOR_VERSION, RUBRIC_VERSION, evidence["input_hash"], verdict,
             1 if critical else 0, judge_mode, rate, now),
        )
        for m in metrics:
            conn.execute(
                "INSERT INTO evaluation_metrics (evaluation_id, metric_key, category, method, status, score, reason, "
                "evidence_refs, severity) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (eval_id, m["metric_key"], m["category"], m["method"], m["status"], m["score"], m["reason"],
                 json.dumps(m["evidence_refs"]), m["severity"]),
            )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return load_evaluation(conn, eval_id)


def load_evaluation(conn: sqlite3.Connection, eval_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT e.*, c.fixture_label FROM evaluations e JOIN conversations c ON c.id = e.conversation_id "
        "WHERE e.id = ?", (eval_id,)).fetchone()
    return _view(conn, row)


def list_evaluations(conn: sqlite3.Connection, conv_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT e.*, c.fixture_label FROM evaluations e JOIN conversations c ON c.id = e.conversation_id "
        "WHERE e.conversation_id = ? ORDER BY e.version DESC", (conv_id,)).fetchall()
    return [_view(conn, r) for r in rows]


def _view(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    stored = {r["metric_key"]: r for r in conn.execute(
        "SELECT * FROM evaluation_metrics WHERE evaluation_id = ?", (row["id"],)).fetchall()}
    metrics = []
    for key, label, category, method in METRICS:
        r = stored.get(key)
        if r is None:
            continue
        metrics.append({"metric_key": key, "label": label, "category": category, "method": method,
                        "status": r["status"], "score": r["score"], "reason": r["reason"],
                        "evidence_refs": json.loads(r["evidence_refs"]), "severity": r["severity"]})
    return {
        "evaluation_id": row["id"],
        "conversation_id": row["conversation_id"],
        "version": row["version"],
        "evaluator_version": row["evaluator_version"],
        "rubric_version": row["rubric_version"],
        "input_hash": row["input_hash"],
        "verdict": row["verdict"],
        "critical_failure": bool(row["critical_failure"]),
        "judge_mode": row["judge_mode"],
        "illustrative_pass_rate": row["illustrative_pass_rate"],
        "fixture_label": row["fixture_label"],
        "created_at": row["created_at"],
        "metrics": metrics,
    }
