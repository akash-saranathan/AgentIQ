"""Tab 2 API: conversation list, the ordered trace, and explicit conversation completion.

The trace returns sanitized, observable events only. It includes an integrity check, so a missing event
shows up as a gap instead of silently disappearing.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.app.agents.banking_agent import Agent1Service, ConversationNotActive, ConversationNotFound
from backend.app.observability.trace import build_trace_view
from backend.app.storage.db import connect

router = APIRouter(prefix="/api")


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


@router.get("/conversations")
def list_conversations(request: Request, limit: int = 50) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    conn = connect(request.app.state.settings.database_path)
    try:
        rows = conn.execute(
            "SELECT c.id, c.scenario_id, c.status, c.runtime_mode, c.created_at, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count, "
            "(SELECT COUNT(*) FROM trace_events t WHERE t.conversation_id = c.id) AS event_count "
            "FROM conversations c ORDER BY c.created_at DESC, c.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return {"conversations": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.get("/conversations/{conversation_id}/trace")
def get_trace(conversation_id: str, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        if conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is None:
            raise _error(404, "CONVERSATION_NOT_FOUND", "No conversation with that ID.")
        return build_trace_view(conn, conversation_id)
    finally:
        conn.close()


@router.post("/conversations/{conversation_id}/complete")
def complete_conversation(conversation_id: str, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        service = Agent1Service(conn, request.app.state.provider)
        return service.complete_conversation(conversation_id)
    except ConversationNotFound:
        raise _error(404, "CONVERSATION_NOT_FOUND", "No conversation with that ID.") from None
    except ConversationNotActive:
        raise _error(409, "CONVERSATION_NOT_ACTIVE", "This conversation has already ended.") from None
    finally:
        conn.close()
