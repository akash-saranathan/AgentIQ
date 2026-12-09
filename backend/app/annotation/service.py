"""Human review workflow: queue, read-only case view, drafts with revisions, and validated submission.

Invariants:
- Reviews are stored apart from the transcript, trace and automated evaluations. Saving never changes them.
- A save only succeeds on the revision the reviewer last saw (optimistic concurrency). A stale save gets a conflict.
- A submitted or approved review is locked until it is explicitly reopened.
- Approval (Phase 7) is done by ``gold.approve``; reopening an approved review and approving again makes a new
  gold version and never changes an earlier one.
- Completeness is checked at submission, not while drafting.
- Several reviewers (Phase 16): each reviewer has their own review of a conversation and can only write that one.
  Other reviewers' ratings are returned only once the reviewer's own review is submitted, so each review is
  independent. Every change is also written to the append-only ``annotation_revisions`` history.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.agents.banking_agent import ConversationNotFound
from backend.app.domain.consent import utc_now
from backend.app.domain.fixtures import run_title
from backend.app.evaluation.rubric import METRICS, RUBRIC_VERSION, SCORED_KEYS
from backend.app.observability.trace import build_trace_view

from .reviewers import LEGACY_REVIEWER, reviewer_name
from .rubric import ERROR_LABELS, RESULTS, SEVERITIES

# Default reviewer for callers that name none: the single identity used before Phase 16.
REVIEWER = LEGACY_REVIEWER
# A submitted or approved review cannot be edited until it is reopened.
LOCKED_STATUSES = ("submitted", "approved")
METRIC_LABELS = {key: label for key, label, *_ in METRICS}


class ReviewNotFound(Exception):
    pass


class RevisionConflict(Exception):
    def __init__(self, current: int) -> None:
        super().__init__(current)
        self.current = current


class ReviewLocked(Exception):
    pass


class ReviewIncomplete(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def _in_queue(conn: sqlite3.Connection, conv_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT c.*, ac.case_key, ac.title, ac.ground_truth_json FROM conversations c "
        "LEFT JOIN annotation_cases ac ON ac.conversation_id = c.id WHERE c.id = ?",
        (conv_id,),
    ).fetchone()
    if row is None:
        raise ConversationNotFound(conv_id)
    # Completed live runs and seeded cases are reviewable. Active conversations are not yet.
    if row["status"] != "completed" and row["case_key"] is None:
        raise ReviewNotFound(conv_id)
    return row


def _annotation_row(conn: sqlite3.Connection, conv_id: str, reviewer: str = REVIEWER) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM annotations WHERE conversation_id = ? AND reviewer_id = ?",
                        (conv_id, reviewer)).fetchone()


def record_revision(conn: sqlite3.Connection, annotation_id: str, action: str, actor: str, now: str,
                    note: str | None = None) -> None:
    """Append the review's current state to its history. Called inside the transaction that changed it."""
    conn.execute(
        "INSERT INTO annotation_revisions (annotation_id, conversation_id, reviewer_id, revision, status, action, "
        "actor_id, note, payload_json, rubric_version, created_at) SELECT id, conversation_id, reviewer_id, revision, "
        "status, ?, ?, ?, payload_json, rubric_version, ? FROM annotations WHERE id = ?",
        (action, actor, note, now, annotation_id))


def revision_history(conn: sqlite3.Connection, annotation_id: str) -> list[dict[str, Any]]:
    return [{"revision": r["revision"], "status": r["status"], "action": r["action"], "actor_id": r["actor_id"],
             "actor_name": reviewer_name(r["actor_id"]), "note": r["note"], "payload": json.loads(r["payload_json"]),
             "rubric_version": r["rubric_version"], "created_at": r["created_at"]}
            for r in conn.execute("SELECT * FROM annotation_revisions WHERE annotation_id = ? ORDER BY id",
                                  (annotation_id,))]


def _annotation_view(row: sqlite3.Row | None, reviewer: str = REVIEWER) -> dict[str, Any]:
    if row is None:
        return {"status": "not_started", "revision": 0, "payload": _blank_payload(), "submitted_at": None,
                "approved_at": None, "updated_at": None, "annotation_id": None, "reviewer_id": reviewer,
                "rubric_version": None}
    return {"status": row["status"], "revision": row["revision"], "payload": json.loads(row["payload_json"]),
            "submitted_at": row["submitted_at"], "approved_at": row["approved_at"], "updated_at": row["updated_at"],
            "annotation_id": row["id"], "reviewer_id": row["reviewer_id"], "rubric_version": row["rubric_version"]}


def other_reviews(conn: sqlite3.Connection, conv_id: str, reviewer: str) -> dict[str, Any]:
    """Other reviewers' submitted reviews of this conversation. Hidden until this reviewer has submitted their own,
    so a review is never swayed by another one; only the count is given before that."""
    own = _annotation_row(conn, conv_id, reviewer)
    rows = conn.execute("SELECT * FROM annotations WHERE conversation_id = ? AND reviewer_id != ? "
                        "AND status IN ('submitted', 'approved') ORDER BY submitted_at, reviewer_id",
                        (conv_id, reviewer)).fetchall()
    visible = own is not None and own["status"] in LOCKED_STATUSES
    return {
        "count": len(rows),
        "visible": visible,
        "reviews": [{**_annotation_view(r), "reviewer_name": reviewer_name(r["reviewer_id"])} for r in rows]
        if visible else [],
    }


def latest_gold(conn: sqlite3.Connection, conv_id: str) -> dict[str, Any] | None:
    """Summary of the newest gold version for a conversation, or None if it was never approved."""
    row = conn.execute(
        "SELECT id, version, human_verdict, approved_at, (SELECT COUNT(*) FROM gold_records g2 "
        "WHERE g2.conversation_id = g.conversation_id) AS versions FROM gold_records g "
        "WHERE conversation_id = ? ORDER BY version DESC LIMIT 1", (conv_id,)).fetchone()
    if row is None:
        return None
    return {"gold_id": row["id"], "version": row["version"], "human_verdict": row["human_verdict"],
            "approved_at": row["approved_at"], "versions": row["versions"]}


def _blank_payload() -> dict[str, Any]:
    return {"ratings": {}, "error_labels": [], "severity": None, "expected_correction": None, "comment": None}


def list_cases(conn: sqlite3.Connection, reviewer: str = REVIEWER) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT c.id, c.scenario_id, c.status, c.fixture_label, c.runtime_mode, c.environment, c.created_at, "
        "ac.case_key, ac.title, "
        "a.status AS review_status, a.revision AS review_revision, "
        "(SELECT COUNT(*) FROM gold_records g WHERE g.conversation_id = c.id) AS gold_versions, "
        "(SELECT COUNT(*) FROM annotations o WHERE o.conversation_id = c.id "
        "AND o.status IN ('submitted', 'approved')) AS submitted_reviews "
        "FROM conversations c "
        "LEFT JOIN annotation_cases ac ON ac.conversation_id = c.id "
        "LEFT JOIN annotations a ON a.conversation_id = c.id AND a.reviewer_id = ? "
        "WHERE (c.status = 'completed' OR ac.case_key IS NOT NULL) "
        # The seeded dashboard dataset (hundreds of conversations) is opened from Tab 6, not listed here (D-102).
        "AND NOT EXISTS (SELECT 1 FROM analytics_cases d WHERE d.conversation_id = c.id AND d.source = 'seeded') "
        "ORDER BY c.created_at DESC, c.id DESC",
        (reviewer,),
    ).fetchall()
    cases = [{
        "conversation_id": r["id"],
        "case_key": r["case_key"],
        "title": r["title"] or run_title(r["scenario_id"]),
        "scenario_id": r["scenario_id"],
        "conversation_status": r["status"],
        "fixture_label": r["fixture_label"],
        "runtime_mode": r["runtime_mode"],
        "environment": r["environment"],
        "review_status": r["review_status"] or "not_started",
        "review_revision": r["review_revision"] or 0,
        "gold_versions": r["gold_versions"],
        # Submitted or approved reviews by any reviewer: the Consistency Agent needs at least two to compare.
        "submitted_reviews": r["submitted_reviews"],
    } for r in rows]
    counts = {"total": len(cases),
              "not_started": sum(1 for c in cases if c["review_status"] == "not_started"),
              "draft": sum(1 for c in cases if c["review_status"] == "draft"),
              "submitted": sum(1 for c in cases if c["review_status"] == "submitted"),
              "approved": sum(1 for c in cases if c["review_status"] == "approved")}
    return {"cases": cases, "counts": counts, "reviewer_id": reviewer, "reviewer_name": reviewer_name(reviewer)}


def get_case(conn: sqlite3.Connection, conv_id: str, reviewer: str = REVIEWER) -> dict[str, Any]:
    row = _in_queue(conn, conv_id)
    messages = [dict(m) for m in conn.execute(
        "SELECT id, seq, actor, content FROM messages WHERE conversation_id = ? ORDER BY seq", (conv_id,))]
    view = build_trace_view(conn, conv_id)
    ground_truth = json.loads(row["ground_truth_json"]) if row["ground_truth_json"] else None
    return {
        "conversation_id": conv_id,
        "title": row["title"] or run_title(row["scenario_id"]),
        "scenario_id": row["scenario_id"],
        "conversation_status": row["status"],
        "fixture_label": row["fixture_label"],
        "runtime_mode": row["runtime_mode"],
        "environment": row["environment"],
        "messages": messages,
        "events": view["events"],
        "integrity": view["integrity"],
        "ground_truth": ground_truth,
        "reviewer_id": reviewer,
        "reviewer_name": reviewer_name(reviewer),
        "review": _annotation_view(_annotation_row(conn, conv_id, reviewer), reviewer),
        "other_reviews": other_reviews(conn, conv_id, reviewer),
        "gold": latest_gold(conn, conv_id),
        "metric_labels": METRIC_LABELS,
        "error_labels": ERROR_LABELS,
    }


def validate_payload(payload: dict[str, Any]) -> list[str]:
    """Checks that apply while drafting: allowed values only. Completeness is checked at submission."""
    problems: list[str] = []
    for key in payload["ratings"]:
        if key not in METRIC_LABELS:
            problems.append(f"Unknown metric: {key}")
    for label in payload["error_labels"]:
        if label not in ERROR_LABELS:
            problems.append(f"Unknown error label: {label}")
    if payload["severity"] is not None and payload["severity"] not in SEVERITIES:
        problems.append(f"Unknown severity: {payload['severity']}")
    return problems


def completeness_problems(payload: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    ratings = payload["ratings"]
    for key, label in METRIC_LABELS.items():
        rating = ratings.get(key)
        if rating is None or rating.get("result") not in RESULTS:
            problems.append(f"Rate '{label}' as pass, fail or N/A.")
            continue
        if rating["result"] in ("fail", "na") and not (rating.get("reason") or "").strip():
            problems.append(f"Give a reason for '{label}' ({rating['result']}).")
        score = rating.get("score")
        if score is not None and key in SCORED_KEYS:
            if rating["result"] == "pass" and score < 4:
                problems.append(f"'{label}' is marked pass but the score is below 4.")
            if rating["result"] == "fail" and score >= 4:
                problems.append(f"'{label}' is marked fail but the score is 4 or 5.")
    failed = [k for k, r in ratings.items() if r.get("result") == "fail"]
    if failed:
        if not payload["error_labels"]:
            problems.append("Select at least one error label when a metric fails.")
        if payload["severity"] not in SEVERITIES:
            problems.append("Choose a severity (minor, major or critical) when a metric fails.")
        if not (payload["expected_correction"] or "").strip():
            problems.append("Describe the expected correction when a metric fails.")
    return problems


def _write(conn: sqlite3.Connection, conv_id: str, base_revision: int, payload: dict[str, Any],
           clock: Callable[[], datetime], submit: bool, reviewer: str = REVIEWER) -> dict[str, Any]:
    now = clock().isoformat()
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = _annotation_row(conn, conv_id, reviewer)
        current = row["revision"] if row else 0
        if row is not None and row["status"] in LOCKED_STATUSES and not submit:
            raise ReviewLocked(conv_id)
        if base_revision != current:
            raise RevisionConflict(current)
        status = "submitted" if submit else "draft"
        submitted_at = now if submit else None
        if row is None:
            annotation_id = f"ANN-{uuid.uuid4().hex[:10].upper()}"
            conn.execute(
                "INSERT INTO annotations (id, conversation_id, reviewer_id, status, revision, payload_json, "
                "created_at, updated_at, submitted_at, rubric_version) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)",
                (annotation_id, conv_id, reviewer, status, json.dumps(payload, sort_keys=True), now, now,
                 submitted_at, RUBRIC_VERSION),
            )
        else:
            annotation_id = row["id"]
            # The review takes the rubric in force when it is saved: only reviews under the same rubric are compared.
            updated = conn.execute(
                "UPDATE annotations SET status = ?, revision = revision + 1, payload_json = ?, updated_at = ?, "
                "submitted_at = ?, rubric_version = ? WHERE id = ? AND revision = ?",
                (status, json.dumps(payload, sort_keys=True), now, submitted_at, RUBRIC_VERSION, row["id"], current),
            ).rowcount
            if updated != 1:  # another writer got in between the read and the write
                raise RevisionConflict(current)
        record_revision(conn, annotation_id, "submitted" if submit else "draft_saved", reviewer, now)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return _annotation_view(_annotation_row(conn, conv_id, reviewer), reviewer)


def save_draft(conn: sqlite3.Connection, conv_id: str, base_revision: int, payload: dict[str, Any],
               clock: Callable[[], datetime] = utc_now, reviewer: str = REVIEWER) -> dict[str, Any]:
    _in_queue(conn, conv_id)
    problems = validate_payload(payload)
    if problems:
        raise ReviewIncomplete(problems)
    return _write(conn, conv_id, base_revision, payload, clock, submit=False, reviewer=reviewer)


def submit(conn: sqlite3.Connection, conv_id: str, base_revision: int,
           clock: Callable[[], datetime] = utc_now, reviewer: str = REVIEWER) -> dict[str, Any]:
    _in_queue(conn, conv_id)
    row = _annotation_row(conn, conv_id, reviewer)
    if row is None:
        raise ReviewIncomplete(["Nothing to submit yet. Save a draft first."])
    if row["status"] in LOCKED_STATUSES:
        raise ReviewLocked(conv_id)
    payload = json.loads(row["payload_json"])
    problems = completeness_problems(payload)
    if problems:
        raise ReviewIncomplete(problems)
    return _write(conn, conv_id, base_revision, payload, clock, submit=True, reviewer=reviewer)


def reopen(conn: sqlite3.Connection, conv_id: str, base_revision: int,
           clock: Callable[[], datetime] = utc_now, reviewer: str = REVIEWER, *, actor: str | None = None,
           action: str = "reopened", note: str | None = None) -> dict[str, Any]:
    """Unlock a submitted or approved review for editing. A resolution can return a review to its reviewer for
    correction (action ``returned_for_correction``, with the resolver as actor and the reason as note)."""
    _in_queue(conn, conv_id)
    row = _annotation_row(conn, conv_id, reviewer)
    if row is None or row["status"] not in LOCKED_STATUSES:
        raise ReviewLocked(conv_id)
    if base_revision != row["revision"]:
        raise RevisionConflict(row["revision"])
    now = clock().isoformat()
    conn.execute("BEGIN IMMEDIATE")
    try:
        updated = conn.execute(
            "UPDATE annotations SET status = 'draft', revision = revision + 1, updated_at = ?, submitted_at = NULL "
            "WHERE id = ? AND revision = ?", (now, row["id"], base_revision)).rowcount
        if updated != 1:
            raise RevisionConflict(row["revision"])
        record_revision(conn, row["id"], action, actor or reviewer, now, note)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return _annotation_view(_annotation_row(conn, conv_id, reviewer), reviewer)
