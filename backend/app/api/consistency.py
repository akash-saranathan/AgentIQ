"""Annotation Consistency API (Phase 16): summary and groups, group detail, configuration, runs, the demonstration
data, and human resolution of inconsistent groups.

Run, seed and resolve may call the AI model for semantic comparisons (one call per pair of similar conversations,
at most engine.MAX_MODEL_CALLS_PER_RUN per run). Without a configured model those comparisons are Unavailable.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.app.annotation import service
from backend.app.annotation.reviewers import ReviewerId
from backend.app.consistency import engine
from backend.app.consistency.config import ConsistencyConfig, config_view, save_config
from backend.app.consistency.demo import seed_demo
from backend.app.storage.db import connect

router = APIRouter(prefix="/api/consistency")

Status = Literal["consistent", "inconsistent", "pending", "unavailable", "resolved"]


def _error(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


class ConfigIn(ConsistencyConfig):
    model_config = ConfigDict(extra="forbid")

    saved_by: ReviewerId


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["reconcile", "request_correction"]
    reason: str = Field(min_length=5, max_length=500)
    resolved_by: ReviewerId
    agreed_result: Literal["pass", "fail", "na"] | None = None
    reviewer_ids: list[ReviewerId] = Field(default_factory=list, max_length=4)


@router.get("")
def overview(request: Request, status: Status | None = None) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        body = engine.summary(conn, status)
        body["model_available"] = request.app.state.judge is not None
        return body
    finally:
        conn.close()


@router.get("/groups/{group_id}")
def group(group_id: str, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return engine.group_detail(conn, group_id)
    except engine.GroupNotFound:
        raise _error(404, "GROUP_NOT_FOUND", "No annotation group with that ID.") from None
    finally:
        conn.close()


@router.get("/config")
def get_config(request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return config_view(conn)
    finally:
        conn.close()


@router.put("/config")
def put_config(body: ConfigIn, request: Request) -> dict[str, Any]:
    """Save the settings as a new version. Results made with the previous version become outdated until the next run."""
    try:
        config = ConsistencyConfig.model_validate(body.model_dump(exclude={"saved_by"}))
    except ValidationError as exc:
        raise _error(422, "INVALID_CONFIG", "The settings are not valid.",
                     problems=[e["msg"] for e in exc.errors()]) from None
    conn = connect(request.app.state.settings.database_path)
    try:
        save_config(conn, config, created_by=body.saved_by)
        return config_view(conn)
    finally:
        conn.close()


@router.post("/run")
def run(request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return engine.run_consistency(conn, request.app.state.judge, trigger="manual")
    finally:
        conn.close()


@router.post("/seed")
def seed(request: Request) -> dict[str, Any]:
    """Create the four illustrative groups (if missing) and run the real consistency check over them."""
    conn = connect(request.app.state.settings.database_path)
    try:
        created = seed_demo(conn)
        result = engine.run_consistency(conn, request.app.state.judge, trigger="seed")
        return {"created": created, "run": result}
    finally:
        conn.close()


@router.post("/groups/{group_id}/resolve")
def resolve(group_id: str, body: ResolveIn, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return engine.resolve(conn, request.app.state.judge, group_id, action=body.action, reason=body.reason,
                              resolved_by=body.resolved_by, agreed_result=body.agreed_result,
                              reviewer_ids=list(body.reviewer_ids))
    except engine.GroupNotFound:
        raise _error(404, "GROUP_NOT_FOUND", "No annotation group with that ID in the current results.") from None
    except engine.NotResolvable as exc:
        raise _error(409, "NOT_RESOLVABLE", str(exc)) from None
    except service.ReviewIncomplete as exc:
        raise _error(422, "REVIEW_INCOMPLETE", "The adjudicated review would be incomplete.",
                     problems=exc.problems) from None
    except service.RevisionConflict:
        raise _error(409, "REVISION_CONFLICT", "A review in this group changed. Reload the group and try again.") from None
    finally:
        conn.close()
