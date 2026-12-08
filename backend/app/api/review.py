"""Tab 3 API: seed the illustrative cases, review queue, saved reviews with revisions, and submission.

Automated results are returned only when the reviewer asks for them (reveal=true), so the default is an
independent human review.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.app.agents.banking_agent import ConversationNotFound
from backend.app.annotation import gold, service
from backend.app.annotation.seed import seed_illustrative_cases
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


@router.get("/cases")
def cases(request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return service.list_cases(conn)
    finally:
        conn.close()


@router.get("/cases/{conversation_id}")
def case(conversation_id: str, request: Request, reveal: bool = False) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        body = service.get_case(conn, conversation_id)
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
def save_draft(conversation_id: str, body: ReviewIn, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return service.save_draft(conn, conversation_id, body.base_revision, _payload(body))
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            service.ReviewLocked, service.ReviewIncomplete) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.post("/cases/{conversation_id}/submit")
def submit(conversation_id: str, body: RevisionIn, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return service.submit(conn, conversation_id, body.base_revision)
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            service.ReviewLocked, service.ReviewIncomplete) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.post("/cases/{conversation_id}/reopen")
def reopen(conversation_id: str, body: RevisionIn, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return service.reopen(conn, conversation_id, body.base_revision)
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            service.ReviewLocked) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()


@router.post("/cases/{conversation_id}/approve")
def approve(conversation_id: str, body: RevisionIn, request: Request) -> dict[str, Any]:
    """Approve a submitted review and create its immutable gold record (simplified demo-reviewer workflow)."""
    conn = connect(request.app.state.settings.database_path)
    try:
        return gold.approve(conn, conversation_id, body.base_revision)
    except (ConversationNotFound, service.ReviewNotFound, service.RevisionConflict,
            gold.ReviewNotSubmitted) as exc:
        raise _map_errors(exc) from None
    finally:
        conn.close()
