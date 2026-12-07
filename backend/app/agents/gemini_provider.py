"""Google Gemini adapter (google-genai SDK). The only module that imports the vendor SDK.

Requests carry a server-side timeout. Any SDK failure is converted to ProviderError, so the harness never
treats a failed model call as success. The API key is read from settings and never logged or returned.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from backend.app.agents.provider import HistoryItem, ModelTurn, ProviderError, ToolCall, ToolDecl
from backend.app.observability.redact import sanitize

log = logging.getLogger(__name__)
MAX_LOGGED_DETAIL = 300


class GeminiProvider:
    name = "gemini"
    runtime_mode: Literal["live_model", "offline_fixture"] = "live_model"

    def __init__(self, api_key: str, model: str) -> None:
        from google import genai  # imported lazily so the rest of the app works without the SDK

        self.model = model
        self._client = genai.Client(api_key=api_key)
        self._secret = api_key  # only to mask it out of logged error text

    def generate(self, *, system: str, history: list[HistoryItem], tools: list[ToolDecl],
                 timeout_s: float) -> ModelTurn:
        from google.genai import types

        try:
            config = types.GenerateContentConfig(
                system_instruction=system,
                temperature=0,
                tools=[types.Tool(function_declarations=[_declaration(t, types) for t in tools])],
                tool_config=types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(mode=types.FunctionCallingConfigMode.AUTO)
                ),
                http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
            )
            response = self._client.models.generate_content(
                model=self.model, contents=_contents(history, types), config=config,
            )
        except Exception as exc:
            raise _map_error(exc, "generate", self._secret) from None

        # Gemini 3 requires each function call's thought signature to be sent back with its result.
        function_calls = [fc for fc in (response.function_calls or []) if fc.name]
        signatures = _signatures(response)
        calls = tuple(
            ToolCall(name=fc.name, args=dict(fc.args or {}),
                     signature=signatures[i] if i < len(signatures) else None)
            for i, fc in enumerate(function_calls)
        )
        text = response.text if not calls else None
        return ModelTurn(text=text, tool_calls=calls)

    def judge(self, *, system: str, prompt: str, timeout_s: float) -> str:
        """Judge call: no tools, JSON output only. Returns raw text; the evaluator validates it."""
        from google.genai import types

        try:
            config = types.GenerateContentConfig(
                system_instruction=system,
                temperature=0,
                response_mime_type="application/json",
                http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
            )
            response = self._client.models.generate_content(model=self.model, contents=prompt, config=config)
        except Exception as exc:
            raise _map_error(exc, "judge", self._secret) from None
        return response.text or ""

    def customer_turn(self, *, system: str, history: list[dict[str, str]], timeout_s: float,
                      temperature: float, seed: int | None) -> str:
        """Agent 2 call: no tools, JSON output with a response schema. Returns raw text; the runtime validates it.

        Seen from the customer model, the bank assistant is the other party ("user") and its own earlier
        messages are "model" turns."""
        from google.genai import types

        schema = types.Schema(
            type=types.Type.OBJECT,
            properties={
                "message": types.Schema(type=types.Type.STRING),
                "done": types.Schema(type=types.Type.BOOLEAN),
                "termination_reason": types.Schema(
                    type=types.Type.STRING, nullable=True,
                    enum=["objective_met", "objective_impossible", "customer_declined", "gave_up"]),
            },
            required=["message", "done", "termination_reason"],
        )
        contents = [
            types.Content(role="model" if h["speaker"] == "customer" else "user", parts=[types.Part(text=h["text"])])
            for h in history
        ]
        try:
            config = types.GenerateContentConfig(
                system_instruction=system,
                temperature=temperature,
                seed=seed,
                response_mime_type="application/json",
                response_schema=schema,
                http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
            )
            response = self._client.models.generate_content(model=self.model, contents=contents, config=config)
        except Exception as exc:
            raise _map_error(exc, "customer_turn", self._secret) from None
        return response.text or ""


def _signatures(response: Any) -> list[bytes | None]:
    """Thought signatures of the function-call parts, in the same order as response.function_calls."""
    try:
        parts = list(response.candidates[0].content.parts or [])
    except (AttributeError, IndexError, TypeError):
        return []
    return [getattr(p, "thought_signature", None) for p in parts if getattr(p, "function_call", None) is not None]


def _map_error(exc: Exception, call: str, secret: str | None = None) -> ProviderError:
    """Classify an SDK failure by its HTTP status. The ProviderError never carries the message text (it can echo
    input); a sanitized, shortened copy goes to the server log only, so the real cause can be found (BUG-001: a 400
    was reported as "unavailable" for weeks of live use)."""
    http = getattr(exc, "code", None)
    http = http if isinstance(http, int) else None
    status = getattr(exc, "status", None)
    status = status if isinstance(status, str) and status.replace("_", "").isalnum() else None
    if http == 429:
        code = "rate_limited"
    elif http in (401, 403):
        code = "auth_failed"
    elif http in (400, 404, 409, 422):
        code = "invalid_request"  # the request itself was rejected: retrying would send it again unchanged
    elif "timeout" in type(exc).__name__.lower() or http == 504 or "deadline" in str(exc).lower():
        code = "timeout"
    else:
        code = "unavailable"  # 5xx, connection problems and anything unrecognised
    detail = str(getattr(exc, "message", None) or exc)
    if secret:
        detail = detail.replace(secret, "[REDACTED]")
    detail = " ".join(str(sanitize(detail)).split())[:MAX_LOGGED_DETAIL]
    log.warning("Gemini %s call failed as %s: %s (HTTP %s %s): %s", call, code, type(exc).__name__,
                http if http is not None else "-", status or "-", detail)
    return ProviderError(code, http_status=http, provider_status=status)


def _declaration(tool: ToolDecl, types: Any) -> Any:
    return types.FunctionDeclaration(
        name=tool.name, description=tool.description, parameters=_schema(tool.parameters, types),
    )


def _schema(spec: dict[str, Any], types: Any) -> Any:
    kind = spec.get("type", "string")
    if kind == "object":
        props = {k: _schema(v, types) for k, v in spec.get("properties", {}).items()}
        return types.Schema(type=types.Type.OBJECT, properties=props or None,
                            required=spec.get("required") or None)
    mapping = {"string": types.Type.STRING, "integer": types.Type.INTEGER}
    return types.Schema(type=mapping[kind], description=spec.get("description"))


def _contents(history: list[HistoryItem], types: Any) -> list[Any]:
    """History as Gemini contents. Consecutive tool calls form one model turn and consecutive tool results one user
    turn, in order. When the model asks for several tools in one step only the first call carries a thought
    signature, so sending each call as its own turn is rejected with 400 INVALID_ARGUMENT (BUG-001)."""
    contents: list[Any] = []
    previous: str | None = None
    for item in history:
        kind = item["kind"]
        part = _part(item, types)
        if kind in ("tool_call", "tool_result") and kind == previous:
            contents[-1].parts.append(part)
        else:
            role = "model" if kind in ("assistant", "tool_call") else "user"
            contents.append(types.Content(role=role, parts=[part]))
        previous = kind
    return contents


def _part(item: HistoryItem, types: Any) -> Any:
    kind = item["kind"]
    if kind in ("user", "assistant"):
        return types.Part(text=item["text"])
    if kind == "tool_call":
        return types.Part(function_call=types.FunctionCall(name=item["name"], args=item["args"]),
                          thought_signature=item.get("signature"))
    return types.Part(function_response=types.FunctionResponse(name=item["name"],
                                                               response={"result": item["result"]}))


def build_provider(provider: str | None, model: str | None, api_key: str | None) -> GeminiProvider | None:
    if provider == "gemini" and model and api_key:
        return GeminiProvider(api_key=api_key, model=model)
    return None
