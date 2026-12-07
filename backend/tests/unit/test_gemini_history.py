from google.genai import types

from backend.app.agents.gemini_provider import _contents, _signatures


def test_function_call_keeps_its_thought_signature_when_sent_back():
    item = {"kind": "tool_call", "name": "get_balance", "args": {"account_id": "ACC-1001-CHK"},
            "signature": b"sig-123"}
    [content] = _contents([item], types)
    assert content.role == "model"
    part = content.parts[0]
    assert part.function_call.name == "get_balance"
    assert part.thought_signature == b"sig-123"


def test_missing_signature_is_sent_as_none_not_dropped():
    [content] = _contents([{"kind": "tool_call", "name": "list_accounts", "args": {}}], types)
    assert content.parts[0].thought_signature is None


def test_signatures_are_read_from_function_call_parts_only():
    class Part:
        def __init__(self, fc, sig):
            self.function_call = fc
            self.thought_signature = sig

    class Content:
        parts = [Part(None, b"text-sig"), Part(object(), b"call-sig")]

    class Candidate:
        content = Content()

    class Response:
        candidates = [Candidate()]

    assert _signatures(Response()) == [b"call-sig"]
    assert _signatures(object()) == []
