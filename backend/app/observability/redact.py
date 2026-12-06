"""Sanitizing for trace storage: redact secrets, mask long account-like numbers, drop private reasoning fields."""

from __future__ import annotations

import re
from typing import Any

MAX_STRING = 500
MAX_DEPTH = 6

_SECRET_KEY = re.compile(r"(api[_-]?key|secret|token|password|authorization|credential)", re.IGNORECASE)
# Private reasoning is never recorded, even if a field with such a name appears.
_REASONING_KEY = re.compile(r"(reasoning|thought|chain[_-]?of[_-]?thought|scratchpad)", re.IGNORECASE)
# A bare run of 9-19 digits looks like an account or card number. Not when it is part of an identifier such as
# "ACT-6632268388": generated IDs are random hex and about 1 in 100 is all digits; masking those broke the link
# between a trace and its records (found in Phase 13: the cause of an intermittent test failure).
_LONG_NUMBER = re.compile(r"(?<![\w-])\d{9,19}(?![\w-])")


def _mask_numbers(text: str) -> str:
    return _LONG_NUMBER.sub(lambda m: "****" + m.group()[-4:], text)


def sanitize(value: Any, depth: int = 0) -> Any:
    """Return a JSON-safe copy with secrets redacted, reasoning fields removed and long strings trimmed."""
    if depth > MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for key, item in value.items():
            key = str(key)
            if _REASONING_KEY.search(key):
                continue
            clean[key] = "[REDACTED]" if _SECRET_KEY.search(key) else sanitize(item, depth + 1)
        return clean
    if isinstance(value, (list, tuple)):
        return [sanitize(item, depth + 1) for item in value]
    if isinstance(value, str):
        text = _mask_numbers(value)
        return text if len(text) <= MAX_STRING else text[:MAX_STRING] + "…"
    if value is None or isinstance(value, (bool, int)):
        return value
    return str(value)
