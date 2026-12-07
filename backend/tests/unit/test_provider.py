import logging

import pytest

from backend.app.agents.gemini_provider import GeminiProvider, _contents, build_provider
from backend.app.agents.provider import ProviderError, ScriptedProvider


def test_no_live_provider_without_full_configuration():
    assert build_provider(None, None, None) is None
    assert build_provider("gemini", "model-x", None) is None
    assert build_provider("other", "model-x", "key") is None


def test_gemini_provider_is_built_only_when_fully_configured():
    provider = build_provider("gemini", "model-x", "fake-key-for-construction-only")
    assert isinstance(provider, GeminiProvider)
    assert provider.runtime_mode == "live_model"
    assert provider.model == "model-x"


class _TimeoutError(Exception):
    pass


class _QuotaError(Exception):
    """Stands in for the SDK's ClientError, which carries the HTTP status as .code."""
    code = 429


class _FailingModels:
    def __init__(self, exc):
        self.exc = exc

    def generate_content(self, **kwargs):
        raise self.exc


@pytest.mark.parametrize("exc,code", [
    (_TimeoutError("request took too long"), "timeout"),
    (RuntimeError("connection reset with secret-looking text sk-123"), "unavailable"),
    (_QuotaError("429 RESOURCE_EXHAUSTED quota for sk-123"), "rate_limited"),
])
def test_sdk_failures_become_provider_errors_without_leaking_messages(exc, code):
    provider = build_provider("gemini", "model-x", "fake-key-for-construction-only")
    provider._client = type("C", (), {"models": _FailingModels(exc)})()
    with pytest.raises(ProviderError) as info:
        provider.generate(system="s", history=[{"kind": "user", "text": "hi"}], tools=[], timeout_s=1)
    assert info.value.code == code
    assert "sk-123" not in str(info.value)


class _ApiError(Exception):
    """Stands in for the SDK's APIError family: HTTP status as .code, the status name as .status."""

    def __init__(self, code, status, message):
        super().__init__(f"{code} {status}. {message}")
        self.code, self.status, self.message = code, status, message


@pytest.mark.parametrize("http,status,code", [
    (400, "INVALID_ARGUMENT", "invalid_request"),
    (404, "NOT_FOUND", "invalid_request"),
    (401, "UNAUTHENTICATED", "auth_failed"),
    (403, "PERMISSION_DENIED", "auth_failed"),
    (429, "RESOURCE_EXHAUSTED", "rate_limited"),
    (500, "INTERNAL", "unavailable"),
    (503, "UNAVAILABLE", "unavailable"),
    (504, "DEADLINE_EXCEEDED", "timeout"),
])
def test_provider_errors_are_classified_by_http_status_and_logged_without_the_key(http, status, code, caplog):
    key = "fake-key-for-construction-only"
    provider = build_provider("gemini", "model-x", key)
    provider._client = type("C", (), {"models": _FailingModels(
        _ApiError(http, status, f"Function call is missing a thought_signature; key={key}; card 4111111111111111"))})()
    caplog.set_level(logging.WARNING)
    with pytest.raises(ProviderError) as info:
        provider.generate(system="s", history=[{"kind": "user", "text": "hi"}], tools=[], timeout_s=1)
    assert (info.value.code, info.value.http_status, info.value.provider_status) == (code, http, status)
    assert key not in str(info.value) and "thought_signature" not in str(info.value)  # no message text in the error
    assert f"HTTP {http} {status}" in caplog.text and "thought_signature" in caplog.text  # the cause is findable
    assert key not in caplog.text and "4111111111111111" not in caplog.text


def test_parallel_tool_calls_become_one_model_turn_and_one_result_turn():
    from google.genai import types
    history = [
        {"kind": "user", "text": "Any recent payments to my card?"},
        {"kind": "tool_call", "name": "list_accounts", "args": {}, "signature": b"s0"},
        {"kind": "tool_result", "name": "list_accounts", "result": {"status": "ok"}},
        {"kind": "tool_call", "name": "search_transactions", "args": {"source_id": "A"}, "signature": b"s1"},
        {"kind": "tool_call", "name": "search_transactions", "args": {"source_id": "B"}, "signature": None},
        {"kind": "tool_result", "name": "search_transactions", "result": {"status": "ok", "n": 1}},
        {"kind": "tool_result", "name": "search_transactions", "result": {"status": "ok", "n": 2}},
    ]
    contents = _contents(history, types)
    assert [(c.role, len(c.parts)) for c in contents] == [("user", 1), ("model", 1), ("user", 1), ("model", 2),
                                                          ("user", 2)]
    calls = contents[3].parts
    assert [p.function_call.args["source_id"] for p in calls] == ["A", "B"]
    assert [p.thought_signature for p in calls] == [b"s1", None]  # only the first call of a step carries one
    assert [p.function_response.response["result"]["n"] for p in contents[4].parts] == [1, 2]


def test_scripted_double_refuses_to_invent_turns():
    with pytest.raises(ProviderError):
        ScriptedProvider().generate(system="s", history=[], tools=[], timeout_s=1)
