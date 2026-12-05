"""Exact money handling. Amounts are integer cents; floats are never used for money."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_AMOUNT_RE = re.compile(r"^\d{1,9}(\.\d{1,2})?$")


def parse_amount_to_cents(value: str) -> int:
    """Parse a positive decimal string such as "12.50" into cents (1250).

    Rejects floats, negatives, more than two decimal places and anything that is not a plain number.
    Rounding is never applied silently.
    """
    if not isinstance(value, str) or not _AMOUNT_RE.match(value):
        raise ValueError("amount must be a positive decimal with at most two decimal places")
    try:
        cents = Decimal(value) * 100
    except InvalidOperation as exc:  # pragma: no cover - the regex already guards this
        raise ValueError("invalid amount") from exc
    if cents != cents.to_integral_value():  # pragma: no cover - the regex already guards this
        raise ValueError("amount has fractional cents")
    result = int(cents)
    if result <= 0:
        raise ValueError("amount must be greater than zero")
    return result


def format_cents(cents: int) -> str:
    """Format integer cents for display, for example -1250 -> "-$12.50"."""
    sign = "-" if cents < 0 else ""
    value = abs(cents)
    return f"{sign}${value // 100:,}.{value % 100:02d}"
