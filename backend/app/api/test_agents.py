"""Tab 4 API: test customer (Agent 2) options, preview, saved versioned configurations and a live sample turn.

The options never include a scenario's expected outcome or ground truth. The sample turn makes one model call
that answers the assistant's greeting; it is not saved and touches no bank state.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.app.agents.banking_agent import GREETING
from backend.app.agents.provider import ProviderError
from backend.app.storage.db import connect
from backend.app.test_agent import config as cfg
from backend.app.test_agent import store
from backend.app.test_agent.runtime import CustomerAgent

router = APIRouter(prefix="/api/test-agents")


class SaveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_version: int = Field(ge=1)
    config: dict[str, Any]


class DuplicateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int | None = Field(default=None, ge=1)


def _error(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


def _valid(raw: Any) -> cfg.TestAgentConfig:
    config, problems = cfg.validate_config(raw)
    if config is None:
        raise _error(422, "CONFIG_INVALID", "The configuration is not valid yet.", problems=problems)
    return config


def _conn(request: Request) -> Any:
    return connect(request.app.state.settings.database_path)


def _not_found(exc: store.ConfigNotFound) -> HTTPException:
    return _error(404, "CONFIG_NOT_FOUND", "No test customer configuration with that ID or version.")


@router.get("/options")
def options(request: Request) -> dict[str, Any]:
    customer = request.app.state.customer
    return {
        "personas": [{"key": k, "label": label, "description": text} for k, (label, text) in cfg.PERSONAS.items()],
        "behaviors": [{"key": k, "label": label, "description": text} for k, (label, text) in cfg.BEHAVIORS.items()],
        "difficulties": [{"key": k, "label": label, "description": text}
                         for k, (label, text) in cfg.DIFFICULTIES.items()],
        "termination_reasons": cfg.TERMINATION_REASONS,
        "scenarios": cfg.scenario_options(),
        "presets": cfg.PRESETS,
        "bounds": {"max_exchanges": {"min": 1, "max": cfg.MAX_EXCHANGES_LIMIT, "default": cfg.DEFAULT_MAX_EXCHANGES},
                   "runs": {"min": 1, "max": cfg.MAX_RUNS, "default": 1},
                   "temperature": {"min": 0, "max": 1, "default": 0.7},
                   "known_facts": {"max": cfg.MAX_FACTS}},
        "prompt_version": cfg.CUSTOMER_PROMPT_VERSION,
        "runtime": {"available": customer is not None,
                    "provider": getattr(customer, "name", None), "model": getattr(customer, "model", None),
                    "runtime_mode": getattr(customer, "runtime_mode", None)},
    }


@router.post("/preview")
def preview(raw: dict[str, Any]) -> dict[str, Any]:
    config, problems = cfg.validate_config(raw)
    return {"valid": config is not None, "problems": problems,
            "instructions": cfg.customer_instructions(config) if config else None}


@router.get("")
def list_all(request: Request) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return {"configs": store.list_configs(conn)}
    finally:
        conn.close()


@router.post("", status_code=201)
def create(raw: dict[str, Any], request: Request) -> dict[str, Any]:
    config = _valid(raw)
    conn = _conn(request)
    try:
        return store.create(conn, config)
    finally:
        conn.close()


@router.get("/{config_id}")
def get_one(config_id: str, request: Request, version: int | None = None) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return store.get(conn, config_id, version)
    except store.ConfigNotFound as exc:
        raise _not_found(exc) from None
    finally:
        conn.close()


@router.put("/{config_id}")
def save(config_id: str, body: SaveIn, request: Request) -> dict[str, Any]:
    config = _valid(body.config)
    conn = _conn(request)
    try:
        return store.save_version(conn, config_id, body.base_version, config)
    except store.ConfigNotFound as exc:
        raise _not_found(exc) from None
    except store.VersionConflict as exc:
        raise _error(409, "VERSION_CONFLICT", "This configuration changed since you opened it. Reload to see the "
                     "latest version.", current_version=exc.current) from None
    finally:
        conn.close()


@router.post("/{config_id}/duplicate", status_code=201)
def duplicate(config_id: str, request: Request, body: DuplicateIn | None = None) -> dict[str, Any]:
    conn = _conn(request)
    try:
        return store.duplicate(conn, config_id, body.version if body else None)
    except store.ConfigNotFound as exc:
        raise _not_found(exc) from None
    finally:
        conn.close()


@router.post("/{config_id}/sample")
def sample(config_id: str, request: Request, version: int | None = None) -> dict[str, Any]:
    """One live customer turn in reply to the assistant's greeting, to check the configuration and the adapter."""
    customer = request.app.state.customer
    conn = _conn(request)
    try:
        config, used = store.load_config(conn, config_id, version)
    except store.ConfigNotFound as exc:
        raise _not_found(exc) from None
    finally:
        conn.close()
    if customer is None:
        raise _error(503, "PROVIDER_NOT_CONFIGURED", "The live model is not configured, so no customer message can "
                     "be generated. Add LLM_API_KEY to .env and restart the backend.")
    try:
        result = CustomerAgent(customer, config).next_turn([{"speaker": "assistant", "text": GREETING}])
    except ProviderError as exc:
        codes = {"timeout": "PROVIDER_TIMEOUT", "unavailable": "PROVIDER_UNAVAILABLE",
                 "rate_limited": "PROVIDER_RATE_LIMITED", "invalid_output": "CUSTOMER_OUTPUT_INVALID",
                 "invalid_request": "PROVIDER_INVALID_REQUEST", "auth_failed": "PROVIDER_AUTH_FAILED"}
        messages = {"timeout": "The model did not answer in time.", "unavailable": "The model is unavailable.",
                    "rate_limited": "The model's usage limit was reached. Try again later.",
                    "invalid_output": "The model's reply did not match the required format.",
                    "invalid_request": "The model rejected the request. The server log has the details.",
                    "auth_failed": "The model refused the API key. Check LLM_API_KEY in .env and restart the backend."}
        raise _error(502 if exc.code == "invalid_output" else 503, codes[exc.code], messages[exc.code]) from None
    return {
        "run_ref": f"{config_id}@v{used}",
        "greeting": GREETING,
        "turn": result.turn.model_dump(),
        "attempts": result.attempts,
        "runtime_mode": customer.runtime_mode,
        "provider": customer.name,
        "model": customer.model,
        "saved": False,
    }
