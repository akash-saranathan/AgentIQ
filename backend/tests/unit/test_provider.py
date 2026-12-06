import pytest

from backend.app.agents.gemini_provider import GeminiProvider, build_provider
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


def test_scripted_double_refuses_to_invent_turns():
    with pytest.raises(ProviderError):
        ScriptedProvider().generate(system="s", history=[], tools=[], timeout_s=1)
