"""Provider-neutral model interface. Domain logic never imports a vendor SDK.

Only ``GeminiProvider`` talks to a real model. ``ScriptedProvider`` is a deterministic test double; its
runs are labelled ``offline_fixture`` and are never presented as live model execution.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ToolDecl:
    name: str
    description: str
    # JSON-schema-like dict using only: type (object|string|integer), properties, required, description.
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]
    # Opaque model token that must be sent back with the call (Gemini 3 thought signatures). Never shown or traced.
    signature: bytes | None = None


@dataclass(frozen=True)
class ModelTurn:
    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()


HistoryItem = dict[str, Any]
"""One of: {"kind":"user","text"}, {"kind":"assistant","text"}, {"kind":"tool_call","name","args"},
{"kind":"tool_result","name","result"}."""


class ProviderError(Exception):
    """Raised for timeouts, unavailable providers and malformed output. Callers never treat this as success."""

    def __init__(self, code: Literal["timeout", "unavailable", "rate_limited", "invalid_output"],
                 message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class ModelProvider(Protocol):
    name: str
    model: str
    runtime_mode: Literal["live_model", "offline_fixture"]

    def generate(self, *, system: str, history: list[HistoryItem], tools: list[ToolDecl],
                 timeout_s: float) -> ModelTurn: ...


@dataclass
class ScriptedProvider:
    """Deterministic double. Replays queued turns; records what it was sent so tests can assert boundaries."""

    turns: list[ModelTurn | Exception] = field(default_factory=list)
    name: str = "scripted-double"
    model: str = "scripted-v1"
    runtime_mode: Literal["live_model", "offline_fixture"] = "offline_fixture"
    calls: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._queue: deque[ModelTurn | Exception] = deque(self.turns)

    def generate(self, *, system: str, history: list[HistoryItem], tools: list[ToolDecl],
                 timeout_s: float) -> ModelTurn:
        self.calls.append({"system": system, "history": list(history),
                           "tool_names": [t.name for t in tools], "timeout_s": timeout_s})
        if not self._queue:
            raise ProviderError("invalid_output", "scripted provider has no more turns")
        item = self._queue.popleft()
        if isinstance(item, Exception):
            raise item
        return item
