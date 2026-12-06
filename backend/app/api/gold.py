"""Tab 3 part B API: browse, inspect and export the gold dataset, and compare it with automated results.

Gold records are read-only here. They are created only by approving a submitted review
(POST /api/review/cases/{id}/approve).
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from backend.app.annotation import gold
from backend.app.storage.db import connect

router = APIRouter(prefix="/api/gold")

Split = Literal["development", "holdout"]
Verdict = Literal["pass", "fail"]


def _filters(split: Split | None, verdict: Verdict | None, scenario_id: str | None, source: str | None,
             all_versions: bool) -> dict[str, Any]:
    return {"split": split, "verdict": verdict, "scenario_id": scenario_id, "source": source,
            "latest_only": not all_versions}


@router.get("")
def list_records(request: Request, split: Split | None = None, verdict: Verdict | None = None,
                 scenario_id: str | None = Query(default=None, max_length=64),
                 source: str | None = Query(default=None, max_length=64),
                 all_versions: bool = False) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return gold.list_gold(conn, **_filters(split, verdict, scenario_id, source, all_versions))
    finally:
        conn.close()


@router.get("/export.jsonl", response_class=PlainTextResponse)
def export(request: Request, split: Split | None = None, verdict: Verdict | None = None,
           scenario_id: str | None = Query(default=None, max_length=64),
           source: str | None = Query(default=None, max_length=64),
           all_versions: bool = False) -> PlainTextResponse:
    conn = connect(request.app.state.settings.database_path)
    try:
        body = gold.export_jsonl(conn, **_filters(split, verdict, scenario_id, source, all_versions))
    finally:
        conn.close()
    return PlainTextResponse(body, media_type="application/x-ndjson", headers={
        "Content-Disposition": f'attachment; filename="{gold.DATASET_VERSION}.jsonl"'})


@router.get("/calibration")
def calibration(request: Request, split: Split | None = None) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return gold.calibration(conn, split=split)
    finally:
        conn.close()


@router.get("/{gold_id}")
def record(gold_id: str, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return gold.get_gold(conn, gold_id)
    except gold.GoldNotFound:
        raise HTTPException(status_code=404, detail={"code": "GOLD_NOT_FOUND",
                                                     "message": "No gold record with that ID."}) from None
    finally:
        conn.close()
