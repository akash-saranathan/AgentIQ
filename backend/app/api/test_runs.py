"""Tab 5 API: start runs or a small batch, watch a run live (Server-Sent Events), stop runs.

The event stream reads stored events, so what is streamed has already been saved. Each event's ID is
"<run_id>:<seq>"; a reconnect sends Last-Event-ID (or ?after=) and receives only the events after it.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app.storage.db import connect
from backend.app.test_agent.config import MAX_RUNS
from backend.app.test_runs import runner

router = APIRouter(prefix="/api/test-runs")

POLL_S = 0.25
KEEPALIVE_S = 15.0
STREAM_LIMIT_S = runner.RUN_TIMEOUT_S + 180


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config_id: str = Field(min_length=1, max_length=40)
    version: int | None = Field(default=None, ge=1)
    runs: int | None = Field(default=None, ge=1, le=MAX_RUNS)
    run_mode: Literal["live_model", "offline_fixture"] = "live_model"


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _conn(request: Request) -> Any:
    return connect(request.app.state.settings.database_path)


def _not_found() -> HTTPException:
    return _error(404, "RUN_NOT_FOUND", "No test run or batch with that ID.")


@router.get("/options")
def options(request: Request) -> dict[str, Any]:
    live: runner.LiveModels = request.app.state.live_models
    conn = _conn(request)
    try:
        return {"live_available": live.available,
                "judge_available": live.judge is not None,
                "customer_model": getattr(live.customer, "model", None),
                "agent_model": getattr(live.agent, "model", None),
                "offline_scenarios": sorted(runner.OFFLINE_CASES),
                "budget": runner.budget(conn)}
    finally:
        conn.close()


@router.post("", status_code=202)
def start(body: StartIn, request: Request) -> dict[str, Any]:
    conn = _conn(request)
    try:
        batch = runner.create_batch(conn, body.config_id, body.version, body.runs, body.run_mode,
                                    request.app.state.live_models)
    except runner.RunRequestError as exc:
        raise _error(exc.status, exc.code, exc.message) from None
    finally:
        conn.close()
    request.app.state.run_executor.submit([r["id"] for r in batch["runs"]])
    return batch


@router.get("/batches")
def batches(request: Request, limit: int = 10) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return {"batches": runner.list_batches(conn, max(1, min(limit, 50)))}
    finally:
        conn.close()


@router.get("/batches/{batch_id}")
def batch(batch_id: str, request: Request) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return runner.batch_view(conn, batch_id)
    except runner.RunNotFound:
        raise _not_found() from None
    finally:
        conn.close()


@router.post("/batches/{batch_id}/stop")
def stop_batch(batch_id: str, request: Request) -> dict[str, Any]:
    conn = _conn(request)
    try:
        runner.batch_view(conn, batch_id)
        return runner.stop_batch(conn, batch_id)
    except runner.RunNotFound:
        raise _not_found() from None
    finally:
        conn.close()


@router.get("/{run_id}")
def run(run_id: str, request: Request) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return runner.run_view(conn, run_id, with_events=True)
    except runner.RunNotFound:
        raise _not_found() from None
    finally:
        conn.close()


@router.post("/{run_id}/stop")
def stop(run_id: str, request: Request) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return runner.request_stop(conn, run_id)
    except runner.RunNotFound:
        raise _not_found() from None
    finally:
        conn.close()


def _poll(path: Path, run_id: str, after: int) -> tuple[list[dict[str, Any]], bool]:
    """One look at the stored events, on a connection opened and closed on the calling thread (SQLite connections
    cannot move between threads). Returns the new events and whether the run has finished."""
    conn = connect(path)
    try:
        new = runner.events_after(conn, run_id, after)
        status = conn.execute("SELECT status FROM test_runs WHERE id = ?", (run_id,)).fetchone()[0]
        return new, status in runner.TERMINAL and not new
    finally:
        conn.close()


def _resume_point(run_id: str, after: int | None, last_event_id: str | None) -> int:
    """Resume after the later of ?after= and Last-Event-ID. A browser reconnects to the same URL (keeping the old
    ?after=) and adds Last-Event-ID, so taking the later one avoids replaying events it already has."""
    points = [max(0, after or 0)]
    if last_event_id and last_event_id.startswith(f"{run_id}:"):
        tail = last_event_id.rsplit(":", 1)[1]
        if tail.isdigit():
            points.append(int(tail))
    return max(points)


@router.get("/{run_id}/events")
def events(run_id: str, request: Request, after: int | None = None,
           last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    conn = _conn(request)
    try:
        runner.run_view(conn, run_id)
    except runner.RunNotFound:
        raise _not_found() from None
    finally:
        conn.close()
    start_seq = _resume_point(run_id, after, last_event_id)
    path = request.app.state.settings.database_path

    async def stream() -> AsyncIterator[str]:
        seq, began, quiet_since = start_seq, time.monotonic(), time.monotonic()
        yield "retry: 2000\n\n"
        while time.monotonic() - began < STREAM_LIMIT_S:
            new, finished = await asyncio.to_thread(_poll, path, run_id, seq)
            for event in new:
                seq = event["seq"]
                yield f"id: {event['id']}\nevent: {event['type']}\ndata: {json.dumps(event)}\n\n"
                if event["type"] == "run_terminal":
                    return
            if new:
                quiet_since = time.monotonic()
                continue
            if finished:
                return
            if time.monotonic() - quiet_since > KEEPALIVE_S:
                quiet_since = time.monotonic()
                yield ": keep-alive\n\n"
            await asyncio.sleep(POLL_S)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
