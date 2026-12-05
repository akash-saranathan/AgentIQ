"""Google Gemini adapter (google-genai SDK). The only module that imports the vendor SDK.

Requests carry a server-side timeout. Any SDK failure is converted to ProviderError, so the harness never
treats a failed model call as success. The API key is read from settings and never logged or returned.
"""

from __future__ import annotations

from typing import Any, Literal

from backend.app.agents.provider import HistoryItem, ModelTurn, ProviderError, ToolCall, ToolDecl


class GeminiProvider:
    name = "gemini"
    runtime_mode: Literal["live_model", "offline_fixture"] = "live_model"

    def __init__(self, api_key: str, model: str) -> None:
        from google import genai  # imported lazily so the rest of the app works without the SDK

        self.model = model
        self._client = genai.Client(api_key=api_key)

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
                model=self.model, contents=[_content(item, types) for item in history], config=config,
            )
        except Exception as exc:
            raise _map_error(exc) from None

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
            raise _map_error(exc) from None
        return response.text or ""


def _signatures(response: Any) -> list[bytes | None]:
    """Thought signatures of the function-call parts, in the same order as response.function_calls."""
    try:
        parts = list(response.candidates[0].content.parts or [])
    except (AttributeError, IndexError, TypeError):
        return []
    return [getattr(p, "thought_signature", None) for p in parts if getattr(p, "function_call", None) is not None]


def _map_error(exc: Exception) -> ProviderError:
    # SDK errors vary; classify by name and never echo the message (it may contain input).
    if "timeout" in type(exc).__name__.lower() or "deadline" in str(exc).lower():
        return ProviderError("timeout")
    return ProviderError("unavailable")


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


def _content(item: HistoryItem, types: Any) -> Any:
    kind = item["kind"]
    if kind == "user":
        return types.Content(role="user", parts=[types.Part(text=item["text"])])
    if kind == "assistant":
        return types.Content(role="model", parts=[types.Part(text=item["text"])])
    if kind == "tool_call":
        return types.Content(role="model", parts=[types.Part(
            function_call=types.FunctionCall(name=item["name"], args=item["args"]),
            thought_signature=item.get("signature"))])
    return types.Content(role="user", parts=[types.Part(
        function_response=types.FunctionResponse(name=item["name"], response={"result": item["result"]}))])


def build_provider(provider: str | None, model: str | None, api_key: str | None) -> GeminiProvider | None:
    if provider == "gemini" and model and api_key:
        return GeminiProvider(api_key=api_key, model=model)
    return None
