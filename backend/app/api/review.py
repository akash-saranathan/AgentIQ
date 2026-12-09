"""Tab 3 API: seed the illustrative cases, review queue, saved reviews with revisions, and submission.

Automated results are returned only when the reviewer asks for them (reveal=true), so the default is an
independent human review.

Phase 16: every call names its reviewer (``?reviewer=``; ``demo-reviewer`` when omitted, as before). Submitting a
review runs the Annotation Consistency Agent, and approval passes its gate; both happen here, in the backend.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.app.agents.banking_agent import ConversationNotFound
from backend.app.annotation import gold, service
from backend.app.annotation.reviewers import LEGACY_REVIEWER, ReviewerId, reviewer_list
from backend.app.annotation.seed import seed_illustrative_cases
from backend.app.consistency import engine
from backend.app.evaluation.engine import list_evaluations
from backend.app.storage.db import connect

router = APIRouter(prefix="/api/review")


class RatingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: Literal["pass", "fail", "na"] | None = None
    score: int | None = Field(default=None, ge=1, le=5)
    reason: str | None = Field(default=None, max_length=500)


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision: int = Field(ge=0)
    ratings: dict[str, RatingIn] = Field(default_factory=dict)
    error_labels: list[str] = Field(default_factory=list, max_length=10)
    severity: Literal["minor", "major", "critical"] | None = None
    expected_correction: str | None = Field(default=None, max_length=1000)
    comment: str | None = Field(default=None, max_length=1000)


class RevisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision: int = Field(ge=0)


def _error(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


def _map_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, (ConversationNotFound, service.ReviewNotFound)):
        return _error(404, "REVIEW_NOT_FOUND", "No reviewable conversation with that ID.")
    if isinstance(exc, service.RevisionConflict):
        return _error(409, "REVISION_CONFLICT",
                      "This review changed since you opened it. Reload to see the latest version.",
                      current_revision=exc.current)
    if isinstance(exc, service.ReviewLocked):
        return _error(409, "REVIEW_LOCKED", "This review is submitted. Reopen it to make changes.")
    if isinstance(exc, service.ReviewIncomplete):
        return _error(422, "REVIEW_INCOMPLETE", "The review is not complete yet.", problems=exc.problems)
    if isinstance(exc, gold.ReviewNotSubmitted):
        return _error(409, "REVIEW_NOT_SUBMITTED", "Only a submitted review can be approved. Submit it first.")
    if isinstance(exc, gold.ConsistencyBlocked):
        return _error(409, "CONSISTENCY_BLOCKED",
                      "This review has not passed the annotation consistency check, so it cannot become gold yet.",
                      problems=exc.status["reasons"], consistency=exc.status)
    raise exc


def _payload(body: ReviewIn) -> dict[str, Any]:
    return {
        "ratings": {k: v.model_dump() for k, v in body.ratings.items()},
        "error_labels": sorted(set(body.error_labels)),
        "severity": body.severity,
        "expected_correction": (body.expected_correction or "").strip() or None,
        "comment": (body.comment or "").strip() or None,
    }


@router.post("/seed")
def seed(request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return {"created": seed_illustrative_cases(conn)}
    finally:
        conn.close()


@router.get("/reviewers")
def reviewers() -> dict[str, Any]:
    """The fictional reviewers of the proof of concept (no sign-in), plus the identity used before Phase 16."""
    return {"reviewers": reviewer_list(), "default": "reviewer-a", "legacy": LEGACY_REVIEWER}


@router.get("/cases")
def cases(request: Request, reviewer: ReviewerId = LEGACY_REVIEWER) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return service.list_cases(conn, reviewer)
    finally:
        conn.close()


def _consistency_of(conn: Any, review: dict[str, Any]) -> dict[str, Any] | None:
    """Where a submitted review stands with the Consistency Agent; None while it is a draft."""
    if review.get("annotation_id") and review["status"] in service.LOCKED_STATUSES:
        return engine.annotation_consistency(conn, review["annotation_id"])
    return None


@router.get("/cases/{conversation_id}")
def case(conversation_id: str, request: Request, reveal: bool = False,
         reviewer: ReviewerId = LEGACY_REVIEWER) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        body = service.get_case(conn, conversation_id, reviewer)
        body["consistency"] = _consistency_of(conn, body["review"])
        if reveal:
            latest = list_evaluations(conn, conversation_id)
            body["automated"] = None if not latest else {
                "verdict": latest[0]["verdict"],
                "critical_failure": latest[0]["critical_failure"],
                "judge_mode": latest[0]["judge_mode"],
                # Which logic made it, so a comparison with the reviewer never hides an older evaluator (Phase 15).
                "evaluator_version": latest[0]["evaluator_version"],
                "rubric_version": latest[0]["rubric_version"],
                "current_logic": latest[0]["current_logic"],
                "metrics": [{"metric_key": m["metric_key"], "status": m["status"], "score": m["score"],
                             "reason": m["reason"], "method": m["method"], "evidence_refs": m["evidence_refs"]}
                            for m in latest[0]["metrics"]],
            }
        return body
    except (ConversationNotFound, service.ReviewNotFound) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.put("/cases/{conversation_id}/draft")
def save_draft(conversation_id: str, body: ReviewIn, request: Request,
               reviewer: ReviewerId = LEGACY_REVIEWER) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return service.save_draft(conn, conversation_id, body.base_revision, _payload(body), reviewer=reviewer)
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            service.ReviewLocked, service.ReviewIncomplete) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.post("/cases/{conversation_id}/submit")
def submit(conversation_id: str, body: RevisionIn, request: Request,
           reviewer: ReviewerId = LEGACY_REVIEWER) -> dict[str, Any]:
    """Submit the review, then run the consistency check for it (model calls only for this conversation's pairs)."""
    conn = connect(request.app.state.settings.database_path)
    try:
        review = service.submit(conn, conversation_id, body.base_revision, reviewer=reviewer)
        engine.run_consistency(conn, request.app.state.judge, trigger="submission", focus={conversation_id})
        return {**review, "consistency": _consistency_of(conn, review)}
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            service.ReviewLocked, service.ReviewIncomplete) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.post("/cases/{conversation_id}/reopen")
def reopen(conversation_id: str, body: RevisionIn, request: Request,
           reviewer: ReviewerId = LEGACY_REVIEWER) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        review = service.reopen(conn, conversation_id, body.base_revision, reviewer=reviewer)
        # A reopened review no longer counts. Refresh the groups without new model calls.
        engine.run_consistency(conn, request.app.state.judge, trigger="reopened", allow_model=False)
        return review
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            service.ReviewLocked) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.post("/cases/{conversation_id}/approve")
def approve(conversation_id: str, body: RevisionIn, request: Request,
            reviewer: ReviewerId = LEGACY_REVIEWER) -> dict[str, Any]:
    """Approve a submitted review and create its immutable gold record, only after the annotation consistency
    gate (refused with CONSISTENCY_BLOCKED otherwise)."""
    conn = connect(request.app.state.settings.database_path)
    try:
        return gold.approve(conn, conversation_id, body.base_revision, reviewer=reviewer,
                            comparator=request.app.state.judge)
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            gold.ReviewNotSubmitted, gold.ConsistencyBlocked) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()
