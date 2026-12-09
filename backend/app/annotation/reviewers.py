"""Reviewer identities for the multi-reviewer proof of concept (Phase 16).

There is no sign-in: the reviewer is chosen on the Annotation page and sent with every review call. The three
reviewers are fictional. ``demo-reviewer`` is the single identity used before Phase 16; it stays so that reviews
and gold records made under it remain readable and editable.
"""

from __future__ import annotations

from typing import Literal

LEGACY_REVIEWER = "demo-reviewer"

REVIEWERS: dict[str, str] = {
    "reviewer-a": "Avery Chen (fictional)",
    "reviewer-b": "Blake Morgan (fictional)",
    "reviewer-c": "Casey Rivera (fictional)",
    LEGACY_REVIEWER: "Demo reviewer (before Phase 16)",
}

ReviewerId = Literal["reviewer-a", "reviewer-b", "reviewer-c", "demo-reviewer"]


def reviewer_name(reviewer_id: str) -> str:
    return REVIEWERS.get(reviewer_id, reviewer_id)


def short_name(reviewer_id: str) -> str:
    """First name only, for sentences such as "Avery assigned Pass"."""
    return reviewer_name(reviewer_id).split(" (")[0].split(" ")[0] if reviewer_id != LEGACY_REVIEWER else "Demo reviewer"


def reviewer_list() -> list[dict[str, str]]:
    return [{"reviewer_id": key, "name": name} for key, name in REVIEWERS.items()]
