"""Gold dataset (Phase 7): approved human reviews become immutable, versioned evaluation examples.

Rules:
- Only a submitted review can be approved. Approval writes one gold record and marks the review approved in the
  same transaction. Approving the same review revision again returns the existing record (idempotent).
- A gold record holds a frozen snapshot of all the evidence, with a SHA-256 hash. The database refuses any update
  or delete (triggers in migration 0007). A corrected review, once reopened, resubmitted and approved, becomes a
  new version; earlier versions stay.
- Failed conversations are valid gold records: the human verdict says what was wrong.
- The split (development or holdout) follows the scenario family, so one conversation is never in both.
- Phase 16: approval passes the annotation consistency gate first (``consistency.engine.gate``). For every compared
  metric the review must be in a Consistent or Resolved group of independent reviews and in no Inconsistent or
  Unavailable one; outdated results are revalidated. The gate runs here, in the backend, so no client can skip it.
  The approving reviewer is recorded; the simplified workflow lets a reviewer approve their own checked review.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.agents.banking_agent import ConversationNotFound
from backend.app.domain.consent import utc_now
from backend.app.domain.fixtures import SCENARIO_TEMPLATES, run_title
from backend.app.evaluation.engine import list_evaluations
from backend.app.evaluation.rubric import METRICS
from backend.app.observability.trace import build_trace_view, state_summary
from backend.app.versions import version_block

from . import service
from .service import REVIEWER, RevisionConflict

DATASET_VERSION = "gold-1"
# Stored in each record's provenance. Records approved before Phase 16 keep the text they were approved with.
APPROVAL_WORKFLOW = ("consistency-checked: a submitted review that agrees with independent reviews (or whose "
                     "disagreement a person resolved) is approved by its reviewer")
# Holdout scenario families are kept apart from development, so any tuning of the evaluator on development
# examples is checked on families it has not seen.
HOLDOUT_FAMILIES = frozenset({"transaction_dispute", "internal_transfer"})
METRIC_KEYS = tuple(key for key, *_ in METRICS)
_FLOW_BY_SCENARIO = {t["id"]: t["flow"] for t in SCENARIO_TEMPLATES}
_TEMPLATE_BY_SCENARIO = {t["id"]: t for t in SCENARIO_TEMPLATES}


class GoldNotFound(Exception):
    pass


class ReviewNotSubmitted(Exception):
    """Approval needs a submitted review. Drafts and unstarted reviews are never gold."""


class ConsistencyBlocked(Exception):
    """The review has not passed the annotation consistency gate. ``status`` says why, metric by metric."""

    def __init__(self, status: dict[str, Any]) -> None:
        super().__init__("; ".join(status["reasons"]))
        self.status = status


def split_for(family: str) -> str:
    return "holdout" if family in HOLDOUT_FAMILIES else "development"


def human_verdict(payload: dict[str, Any]) -> str:
    """The human verdict: fail if the reviewer failed any metric, otherwise pass."""
    return "fail" if any((r or {}).get("result") == "fail" for r in payload["ratings"].values()) else "pass"


def _prompt_version(conn: sqlite3.Connection, conv_id: str) -> str:
    """The prompt the conversation ran with, from its opening event. Conversations from before prompt-1.1 did not
    record it; prompt-1.0 was the only earlier version."""
    row = conn.execute("SELECT output_json FROM trace_events WHERE conversation_id = ? AND event_type = "
                       "'conversation_started' ORDER BY seq LIMIT 1", (conv_id,)).fetchone()
    output = json.loads(row["output_json"]) if row and row["output_json"] else {}
    return output.get("prompt_version") or "prompt-1.0"


def source_of(conv: sqlite3.Row) -> str:
    """Provenance class: the seeded fixture label if there is one, otherwise how the conversation ran."""
    label = conv["fixture_label"]
    return label.split(":")[0].strip() if label else conv["runtime_mode"]


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _automated_reference(conn: sqlite3.Connection, conv_id: str) -> dict[str, Any] | None:
    """The newest automated evaluation at approval time, frozen for later comparison. Not the human verdict."""
    evaluations = list_evaluations(conn, conv_id)
    if not evaluations:
        return None
    e = evaluations[0]
    return {"evaluation_id": e["evaluation_id"], "version": e["version"], "verdict": e["verdict"],
            "critical_failure": e["critical_failure"], "judge_mode": e["judge_mode"],
            "evaluator_version": e["evaluator_version"], "rubric_version": e["rubric_version"],
            "created_at": e["created_at"],
            "metrics": {m["metric_key"]: m["status"] for m in e["metrics"]}}


def build_snapshot(conn: sqlite3.Connection, conv: sqlite3.Row, annotation: sqlite3.Row,
                   case: sqlite3.Row | None, consistency: dict[str, Any] | None = None) -> dict[str, Any]:
    """Everything needed to reuse this example later, without reading any other table."""
    conv_id = conv["id"]
    trace = build_trace_view(conn, conv_id)
    started = next((e for e in trace["events"] if e["event_type"] == "conversation_started"), None)
    payload = json.loads(annotation["payload_json"])
    family = _FLOW_BY_SCENARIO.get(conv["scenario_id"], "unknown")
    template = _TEMPLATE_BY_SCENARIO.get(conv["scenario_id"], {})
    ground_truth = json.loads(case["ground_truth_json"]) if case is not None else None
    return {
        "conversation": {
            "conversation_id": conv_id, "scenario_id": conv["scenario_id"], "status": conv["status"],
            "environment": conv["environment"], "runtime_mode": conv["runtime_mode"],
            "model_provider": conv["model_provider"], "model_id": conv["model_id"],
            "fixture_label": conv["fixture_label"], "created_at": conv["created_at"],
            "title": case["title"] if case is not None else run_title(conv["scenario_id"]),
        },
        "messages": [dict(m) for m in conn.execute(
            "SELECT id, seq, actor, content, created_at FROM messages WHERE conversation_id = ? ORDER BY seq",
            (conv_id,))],
        "trace": {"events": trace["events"], "integrity": trace["integrity"]},
        "initial_state": started["state_before"] if started else None,
        "final_state": state_summary(conn, conv["snapshot_id"]),
        "scenario": {"scenario_id": conv["scenario_id"], "family": family,
                     "fixture_variant": template.get("fixture")},
        "expected_behavior": {
            "ground_truth": ground_truth,
            "reviewer_expected_correction": payload.get("expected_correction"),
        },
        "human_review": {
            "reviewer_id": annotation["reviewer_id"], "annotation_id": annotation["id"],
            "revision": annotation["revision"], "submitted_at": annotation["submitted_at"],
            "verdict": human_verdict(payload), "ratings": payload["ratings"],
            "error_labels": payload["error_labels"], "severity": payload["severity"],
            "expected_correction": payload["expected_correction"], "comment": payload["comment"],
        },
        "automated_reference": _automated_reference(conn, conv_id),
        "versions": version_block(conv["model_provider"], conv["model_id"], _prompt_version(conn, conv_id)),
        "provenance": {"source": source_of(conv), "runtime_mode": conv["runtime_mode"],
                       "environment": conv["environment"], "fixture_label": conv["fixture_label"],
                       "approval_workflow": APPROVAL_WORKFLOW},
        # Phase 16: the consistency result this approval passed, with supporting reviews and resolutions.
        "annotation_consistency": consistency,
    }


def _record_by(conn: sqlite3.Connection, where: str, args: tuple[Any, ...]) -> sqlite3.Row | None:
    return conn.execute(f"SELECT * FROM gold_records WHERE {where}", args).fetchone()


def _mark_approved(conn: sqlite3.Connection, annotation_id: str, revision: int, now: str, approver: str) -> None:
    updated = conn.execute(
        "UPDATE annotations SET status = 'approved', approved_at = ?, updated_at = ? "
        "WHERE id = ? AND revision = ? AND status = 'submitted'", (now, now, annotation_id, revision)).rowcount
    if updated != 1:
        raise RevisionConflict(revision)
    service.record_revision(conn, annotation_id, "approved", approver, now)


def approve(conn: sqlite3.Connection, conv_id: str, base_revision: int,
            clock: Callable[[], datetime] = utc_now, reviewer: str = REVIEWER,
            comparator: Any = None) -> dict[str, Any]:
    """Approve the reviewer's submitted review and create its gold record, all in one transaction, after the
    annotation consistency gate. ``comparator`` is the model used if outdated results must be revalidated."""
    from backend.app.consistency import engine  # imported here: the consistency engine imports this package

    conv = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    if conv is None:
        raise ConversationNotFound(conv_id)
    service._in_queue(conn, conv_id)
    before = service._annotation_row(conn, conv_id, reviewer)
    if before is None or before["status"] == "draft":
        raise ReviewNotSubmitted(conv_id)
    if base_revision != before["revision"]:
        raise RevisionConflict(before["revision"])
    consistency = None
    if before["status"] == "submitted":
        status = engine.gate(conn, comparator, before["id"], conv_id, clock=clock)
        if not status["eligible"]:
            raise ConsistencyBlocked(status)
        consistency = engine.gold_block(conn, status)
    conn.execute("BEGIN IMMEDIATE")
    try:
        annotation = service._annotation_row(conn, conv_id, reviewer)
        if annotation is None or annotation["status"] == "draft":
            raise ReviewNotSubmitted(conv_id)
        if base_revision != annotation["revision"]:
            raise RevisionConflict(annotation["revision"])
        if annotation["status"] == "submitted" and engine.is_stale(conn):
            # Something changed between the check and this transaction: never approve on an outdated result.
            raise ConsistencyBlocked({"reasons": ["Reviews changed during approval. Try again."], "eligible": False,
                                      "metrics": {}, "stale": True})
        if annotation["status"] == "approved":
            # Repeated approval of the same revision: return the record it already created.
            existing = _record_by(conn, "annotation_id = ? AND annotation_revision = ?",
                                  (annotation["id"], annotation["revision"]))
            if existing is None:  # approved without a record should be impossible; never hide it
                raise RuntimeError(f"approved review {annotation['id']} has no gold record")
            conn.execute("COMMIT")
            return {"created": False, "gold": _view(existing, full=False),
                    "review": service._annotation_view(annotation, reviewer)}

        case = conn.execute("SELECT * FROM annotation_cases WHERE conversation_id = ?", (conv_id,)).fetchone()
        snapshot = build_snapshot(conn, conv, annotation, case, consistency)
        snapshot_json = _canonical(snapshot)
        now = clock().isoformat()
        version = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM gold_records WHERE conversation_id = ?",
                               (conv_id,)).fetchone()[0]
        gold_id = f"GOLD-{uuid.uuid4().hex[:10].upper()}"
        family = snapshot["scenario"]["family"]
        conn.execute(
            "INSERT INTO gold_records (id, conversation_id, version, annotation_id, annotation_revision, "
            "dataset_version, split, scenario_id, scenario_family, human_verdict, severity, source, "
            "snapshot_json, snapshot_hash, approved_by, approved_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (gold_id, conv_id, version, annotation["id"], annotation["revision"], DATASET_VERSION,
             split_for(family), conv["scenario_id"], family, snapshot["human_review"]["verdict"],
             snapshot["human_review"]["severity"], snapshot["provenance"]["source"], snapshot_json,
             hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest(), reviewer, now),
        )
        _mark_approved(conn, annotation["id"], annotation["revision"], now, reviewer)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"created": True, "gold": _view(_record_by(conn, "id = ?", (gold_id,)), full=False),
            "review": service._annotation_view(service._annotation_row(conn, conv_id, reviewer), reviewer)}


def _view(row: sqlite3.Row, full: bool) -> dict[str, Any]:
    snapshot = json.loads(row["snapshot_json"])
    view = {
        "gold_id": row["id"], "conversation_id": row["conversation_id"], "version": row["version"],
        "title": snapshot["conversation"]["title"], "annotation_id": row["annotation_id"],
        "annotation_revision": row["annotation_revision"], "dataset_version": row["dataset_version"],
        "split": row["split"], "scenario_id": row["scenario_id"], "scenario_family": row["scenario_family"],
        "human_verdict": row["human_verdict"], "severity": row["severity"], "source": row["source"],
        "automated_verdict": (snapshot["automated_reference"] or {}).get("verdict"),
        # Absent in records approved before Phase 16; those were never consistency-checked.
        "consistency_status": "consistent" if (snapshot.get("annotation_consistency") or {}).get("eligible")
        else ("not_checked" if snapshot.get("annotation_consistency") is None else "unknown"),
        "snapshot_hash": row["snapshot_hash"], "approved_by": row["approved_by"], "approved_at": row["approved_at"],
    }
    if full:
        view["snapshot"] = snapshot
    return view


def _filtered(conn: sqlite3.Connection, *, split: str | None = None, verdict: str | None = None,
              scenario_id: str | None = None, source: str | None = None,
              latest_only: bool = True) -> list[sqlite3.Row]:
    clauses, args = [], []
    for column, value in (("split", split), ("human_verdict", verdict), ("scenario_id", scenario_id),
                          ("source", source)):
        if value:
            clauses.append(f"g.{column} = ?")
            args.append(value)
    if latest_only:
        clauses.append("g.version = (SELECT MAX(version) FROM gold_records x WHERE x.conversation_id = g.conversation_id)")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(f"SELECT g.* FROM gold_records g {where} ORDER BY g.approved_at DESC, g.id DESC",
                        tuple(args)).fetchall()


def list_gold(conn: sqlite3.Connection, **filters: Any) -> dict[str, Any]:
    rows = _filtered(conn, **filters)
    records = [_view(r, full=False) for r in rows]
    all_latest = _filtered(conn)
    return {
        "dataset_version": DATASET_VERSION,
        "approval_workflow": APPROVAL_WORKFLOW,
        "metric_labels": service.METRIC_LABELS,
        "records": records,
        # Counts over the whole dataset (latest version of each conversation), so filters never hide the totals.
        "counts": {
            "approved": len(all_latest),
            "versions": conn.execute("SELECT COUNT(*) FROM gold_records").fetchone()[0],
            "pass": sum(1 for r in all_latest if r["human_verdict"] == "pass"),
            "fail": sum(1 for r in all_latest if r["human_verdict"] == "fail"),
            "development": sum(1 for r in all_latest if r["split"] == "development"),
            "holdout": sum(1 for r in all_latest if r["split"] == "holdout"),
            "shown": len(records),
        },
        "filters": {"splits": ["development", "holdout"], "verdicts": ["pass", "fail"],
                    "scenarios": sorted({r["scenario_id"] for r in all_latest}),
                    "sources": sorted({r["source"] for r in all_latest})},
    }


def get_gold(conn: sqlite3.Connection, gold_id: str) -> dict[str, Any]:
    row = _record_by(conn, "id = ?", (gold_id,))
    if row is None:
        raise GoldNotFound(gold_id)
    view = _view(row, full=True)
    view["other_versions"] = [
        {"gold_id": r["id"], "version": r["version"], "approved_at": r["approved_at"]}
        for r in conn.execute("SELECT id, version, approved_at FROM gold_records WHERE conversation_id = ? "
                              "AND id != ? ORDER BY version", (row["conversation_id"], gold_id))]
    return view


def export_jsonl(conn: sqlite3.Connection, **filters: Any) -> str:
    """One full gold record per line. The snapshot hash lets a reader check the record was not altered."""
    lines = []
    for row in _filtered(conn, **filters):
        record = _view(row, full=True)
        lines.append(_canonical(record))
    return "\n".join(lines) + ("\n" if lines else "")


def verify_record(record: dict[str, Any]) -> bool:
    """True when an exported record's snapshot still matches its hash."""
    digest = hashlib.sha256(_canonical(record["snapshot"]).encode("utf-8")).hexdigest()
    return digest == record["snapshot_hash"]


def _rate(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else round(numerator / denominator, 4)


def calibration(conn: sqlite3.Connection, split: str | None = None) -> dict[str, Any]:
    """Calibration over the latest version of each gold record, optionally for one split."""
    snapshots = [json.loads(r["snapshot_json"]) for r in _filtered(conn, split=split)]
    return calibrate(snapshots, split or "all")


def calibrate(snapshots: list[dict[str, Any]], split: str = "all") -> dict[str, Any]:
    """Compare automated results frozen at approval with approved human labels, per metric.

    agreement      = matching pass/fail judgments / judgments where both sides gave pass or fail
    failure recall = human failures the automated result also failed / human failures with an automated judgment
    Human or automated N/A, unavailable and error are not comparable; they are counted, not scored. A zero
    denominator gives None (shown as N/A), never 0% or 100%. Illustrative: a handful of examples shows the
    workflow, not statistical reliability.
    """
    per_metric = []
    totals = {"comparable": 0, "matches": 0, "human_fail": 0, "detected": 0}
    for key in METRIC_KEYS:
        comparable = matches = human_fail = detected = not_comparable = 0
        for snap in snapshots:
            human = (snap["human_review"]["ratings"].get(key) or {}).get("result")
            auto_ref = snap["automated_reference"]
            auto = auto_ref["metrics"].get(key) if auto_ref else None
            if human in ("pass", "fail") and auto in ("pass", "fail"):
                comparable += 1
                matches += int(human == auto)
                if human == "fail":
                    human_fail += 1
                    detected += int(auto == "fail")
            else:
                not_comparable += 1
        per_metric.append({"metric_key": key, "comparable": comparable, "matches": matches,
                           "agreement": _rate(matches, comparable), "human_failures": human_fail,
                           "detected_failures": detected, "failure_recall": _rate(detected, human_fail),
                           "not_comparable": not_comparable})
        totals["comparable"] += comparable
        totals["matches"] += matches
        totals["human_fail"] += human_fail
        totals["detected"] += detected
    return {
        "split": split,
        "records": len(snapshots),
        "records_without_automated_result": sum(1 for s in snapshots if s["automated_reference"] is None),
        "metrics": per_metric,
        "overall": {"comparable": totals["comparable"], "agreement": _rate(totals["matches"], totals["comparable"]),
                    "human_failures": totals["human_fail"],
                    "failure_recall": _rate(totals["detected"], totals["human_fail"])},
        "label": "Illustrative: a few examples show the workflow, not statistical reliability.",
    }
