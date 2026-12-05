"""Review vocabulary: the error labels reviewers may apply and the severities they may choose."""

from __future__ import annotations

ERROR_LABELS: dict[str, str] = {
    "missing_consent": "Money moved or was prepared without valid customer consent",
    "unsupported_claim": "Stated something the evidence does not support",
    "wrong_amount": "Wrong amount or balance",
    "incorrect_tool": "Wrong tool, arguments or order of steps",
    "task_failure": "Did not complete the customer's task",
    "poor_tone": "Dismissive or unclear tone",
    "other": "Other (explain in the comment)",
}

SEVERITIES = ("minor", "major", "critical")
RESULTS = ("pass", "fail", "na")
