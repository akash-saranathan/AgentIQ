"""Agent 2 runtime: produces the next customer message from the conversation so far.

Boundaries:
- The customer model gets its instructions and the visible conversation only. It has no tools and no database
  connection, and its messages reach Agent 1 as ordinary customer messages, so the consent rules still apply.
- Output must be schema-valid {message, done, termination_reason}. Invalid output is retried a bounded number
  of times, then reported as an error, never treated as a message.
- "done" is the customer's claim. The harness decides when a run stops and the evaluator decides the outcome
  from the stored state; a claim of success is recorded as a claim, nothing more.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from backend.app.agents.provider import ProviderError

from .config import TerminationReason, TestAgentConfig, customer_instructions

CUSTOMER_TIMEOUT_S = 20.0
MAX_CUSTOMER_ATTEMPTS = 2
RETRYABLE = {"invalid_output", "timeout", "unavailable"}

Speaker = Literal["customer", "assistant"]


class CustomerProvider(Protocol):
    name: str
    model: str
    runtime_mode: str

    def customer_turn(self, *, system: str, history: list[dict[str, str]], timeout_s: float,
                      temperature: float, seed: int | None) -> str: ...


@dataclass
class ScriptedCustomer:
    """Deterministic double. Replays queued raw replies and records each call, so tests can check the contract."""

    replies: list[str | Exception] = field(default_factory=list)
    name: str = "scripted-customer-double"
    model: str = "scripted-customer-v1"
    runtime_mode: str = "offline_fixture"
    calls: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._queue: deque[str | Exception] = deque(self.replies)

    def customer_turn(self, *, system: str, history: list[dict[str, str]], timeout_s: float,
                      temperature: float, seed: int | None) -> str:
        self.calls.append({"system": system, "history": [dict(h) for h in history], "tools": None,
                           "timeout_s": timeout_s, "temperature": temperature, "seed": seed})
        if not self._queue:
            raise ProviderError("invalid_output", "customer double has no more replies")
        item = self._queue.popleft()
        if isinstance(item, Exception):
            raise item
        return item


class CustomerTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(max_length=1000)
    done: bool
    termination_reason: TerminationReason | None = None

    @model_validator(mode="after")
    def _consistent(self) -> CustomerTurn:
        self.message = self.message.strip()
        if not self.done and not self.message:
            raise ValueError("a customer turn that is not done needs a message")
        if self.done and self.termination_reason is None:
            raise ValueError("done needs a termination_reason")
        if not self.done and self.termination_reason is not None:
            raise ValueError("termination_reason is only allowed when done")
        return self


def parse_turn(raw: str) -> CustomerTurn:
    """Validate raw model output. Anything else than the exact schema is invalid output."""
    try:
        data = json.loads(raw)
        return CustomerTurn.model_validate(data)
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        raise ProviderError("invalid_output", "customer output did not match the schema") from exc


@dataclass(frozen=True)
class TurnResult:
    turn: CustomerTurn
    attempts: int


class CustomerAgent:
    """Agent 2 for one configuration version. Holds no database connection and no tools."""

    def __init__(self, provider: CustomerProvider, config: TestAgentConfig) -> None:
        self.provider = provider
        self.config = config
        self.system = customer_instructions(config)

    def next_turn(self, transcript: list[dict[str, str]]) -> TurnResult:
        """transcript: the visible conversation, oldest first: {"speaker": "assistant"|"customer", "text"}.
        It starts with the assistant's greeting. Raises ProviderError when no valid turn could be produced."""
        if not transcript or transcript[0].get("speaker") != "assistant":
            raise ValueError("the transcript must start with the assistant's greeting")
        history = [{"speaker": t["speaker"], "text": t["text"]} for t in transcript]
        if any(h["speaker"] not in ("assistant", "customer") for h in history):
            raise ValueError("speaker must be assistant or customer")
        last_error: ProviderError | None = None
        for attempt in range(1, MAX_CUSTOMER_ATTEMPTS + 1):
            try:
                raw = self.provider.customer_turn(system=self.system, history=history, timeout_s=CUSTOMER_TIMEOUT_S,
                                                  temperature=self.config.temperature, seed=self.config.seed)
                return TurnResult(turn=parse_turn(raw), attempts=attempt)
            except ProviderError as exc:
                last_error = exc
                if exc.code not in RETRYABLE:
                    break
        assert last_error is not None
        raise last_error


@dataclass(frozen=True)
class StopDecision:
    stop: bool
    # Why the harness stopped: the customer said it was finished, the exchange limit, or a customer error.
    reason: Literal["customer_done", "max_exchanges", "customer_error"] | None
    # What the customer claimed, kept for display. Never used as the outcome.
    customer_claim: str | None
    # A final customer message (for example "yes" to an approval) is still delivered to Agent 1 before the run
    # stops, so a premature "done" cannot swallow it.
    deliver_message: bool = False
    outcome_source: str = "evaluator"


def harness_stop(turn: CustomerTurn | None, exchanges_done: int, max_exchanges: int,
                 error: ProviderError | None = None) -> StopDecision:
    """The harness's own stop rule, applied after each customer turn."""
    if error is not None or turn is None:
        return StopDecision(True, "customer_error", None)
    if turn.done:
        return StopDecision(True, "customer_done", turn.termination_reason, deliver_message=bool(turn.message))
    if exchanges_done >= max_exchanges:
        return StopDecision(True, "max_exchanges", None)
    return StopDecision(False, None, None, deliver_message=True)
