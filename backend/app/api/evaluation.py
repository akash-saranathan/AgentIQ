"""Tab 2 part B API: run an evaluation and list stored, versioned results.

Results always show every metric with its status, method and evidence. An unavailable judge produces
INCOMPLETE, never PASS.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.app.agents.banking_agent import ConversationNotFound
from backend.app.evaluation.engine import evaluate, list_evaluations
from backend.app.storage.db import connect

router = APIRouter(prefix="/api")


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND",
                                                  "message": "No conversation with that ID."})


@router.post("/conversations/{conversation_id}/evaluate")
def run_evaluation(conversation_id: str, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return evaluate(conn, conversation_id, request.app.state.judge)
    except ConversationNotFound:
        raise _not_found() from None
    finally:
        conn.close()


@router.get("/conversations/{conversation_id}/evaluations")
def get_evaluations(conversation_id: str, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        if conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is None:
            raise _not_found()
        return {"evaluations": list_evaluations(conn, conversation_id)}
    finally:
        conn.close()
