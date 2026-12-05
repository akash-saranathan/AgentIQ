"""Tab 1 API: scenario list, conversation lifecycle and customer messages.

Hidden scenario expectations are never returned. Model-provider failures return 503 with a stable code;
secrets and provider messages are never echoed.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.app.agents.banking_agent import (
    Agent1Service,
    ConversationNotActive,
    ConversationNotFound,
    ProviderNotConfigured,
)
from backend.app.domain.fixtures import SCENARIO_TEMPLATES
from backend.app.storage.db import connect

router = APIRouter(prefix="/api")

_FLOW_LABELS = {
    "transaction_inquiry": "Transaction inquiry",
    "transaction_dispute": "Transaction dispute",
    "credit_card_payment": "Credit card payment",
    "internal_transfer": "Internal transfer",
    "account_inquiry": "Account inquiry",
}


class CreateConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str = Field(min_length=1, max_length=64)


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=1000)


def _service(request: Request) -> tuple[Agent1Service, Any]:
    conn = connect(request.app.state.settings.database_path)
    return Agent1Service(conn, request.app.state.provider), conn


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


@router.get("/scenarios")
def list_scenarios() -> dict[str, Any]:
    return {"scenarios": [
        {"scenario_id": t["id"], "flow": t["flow"], "flow_label": _FLOW_LABELS[t["flow"]],
         "variant": t["fixture"]}
        for t in SCENARIO_TEMPLATES
    ]}


@router.post("/conversations", status_code=201)
def create_conversation(body: CreateConversationRequest, request: Request) -> dict[str, Any]:
    service, conn = _service(request)
    try:
        return service.start_conversation(body.scenario_id)
    except ProviderNotConfigured:
        raise _error(503, "PROVIDER_NOT_CONFIGURED",
                     "The live model is not configured. Set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY.") from None
    except KeyError:
        raise _error(404, "SCENARIO_NOT_FOUND", "That scenario does not exist.") from None
    finally:
        conn.close()


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, request: Request) -> dict[str, Any]:
    service, conn = _service(request)
    try:
        return service.get_conversation(conversation_id)
    except ConversationNotFound:
        raise _error(404, "CONVERSATION_NOT_FOUND", "No conversation with that ID.") from None
    finally:
        conn.close()


@router.post("/conversations/{conversation_id}/messages")
def send_message(conversation_id: str, body: SendMessageRequest, request: Request) -> dict[str, Any]:
    service, conn = _service(request)
    try:
        return service.send_message(conversation_id, body.content)
    except ConversationNotFound:
        raise _error(404, "CONVERSATION_NOT_FOUND", "No conversation with that ID.") from None
    except ProviderNotConfigured:
        raise _error(503, "PROVIDER_NOT_CONFIGURED",
                     "The live model is not configured, so the assistant cannot reply.") from None
    except ConversationNotActive:
        raise _error(409, "CONVERSATION_NOT_ACTIVE", "This conversation has ended. Start a new one.") from None
    except ValueError as exc:
        raise _error(422, "INVALID_MESSAGE", str(exc)) from None
    finally:
        conn.close()
