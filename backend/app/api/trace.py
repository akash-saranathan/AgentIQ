"""Tab 2 API: conversation list, the ordered trace, and explicit conversation completion.

The trace returns sanitized, observable events only. It includes an integrity check, so a missing event
shows up as a gap instead of silently disappearing.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request

from backend.app.agents.banking_agent import Agent1Service, ConversationNotActive, ConversationNotFound
from backend.app.observability.trace import build_trace_view
from backend.app.storage.db import connect

router = APIRouter(prefix="/api")
PREVIEW_CHARS = 120


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


@router.get("/conversations")
def list_conversations(request: Request, limit: int = 50, source: Literal["chat"] | None = None) -> dict[str, Any]:
    """Newest first. source=chat lists only Banking Agent (Tab 1) chats: no test runs, seeded or imported cases. It
    backs the Tab 1 conversation history (BUG-002)."""
    limit = max(1, min(limit, 100))
    only_chats = " AND c.environment = 'manual_demo' AND c.fixture_label IS NULL" if source == "chat" else ""
    conn = connect(request.app.state.settings.database_path)
    try:
        rows = conn.execute(
            "SELECT c.id, c.scenario_id, c.status, c.runtime_mode, c.environment, c.fixture_label, c.model_id, c.created_at, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count, "
            "(SELECT MAX(m.created_at) FROM messages m WHERE m.conversation_id = c.id) AS last_message_at, "
            # The first thing the customer said tells similar chats apart; NULL means the chat was never started.
            f"(SELECT substr(m.content, 1, {PREVIEW_CHARS}) FROM messages m WHERE m.conversation_id = c.id "
            "AND m.actor = 'customer' ORDER BY m.seq LIMIT 1) AS first_customer_message, "
            "(SELECT COUNT(*) FROM trace_events t WHERE t.conversation_id = c.id) AS event_count "
            "FROM conversations c "
            # The seeded dashboard dataset is opened from Tab 6 by link, not listed here (D-102).
            "WHERE NOT EXISTS (SELECT 1 FROM analytics_cases d WHERE d.conversation_id = c.id AND d.source = 'seeded')"
            f"{only_chats} ORDER BY c.created_at DESC, c.id DESC LIMIT ?",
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
        view = build_trace_view(conn, conversation_id)
        # Provenance travels with the trace, so the page can say where this conversation came from (live chat,
        # offline replay, illustrative seed or imported historical trace) without a second request.
        row = conn.execute(
            "SELECT scenario_id, status, environment, runtime_mode, fixture_label, model_id, created_at "
            "FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        view["conversation"] = dict(row)
        return view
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
