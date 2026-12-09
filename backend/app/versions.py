"""Version labels stored with results, so records made at different times stay comparable.

Bump a label whenever the thing it names changes behavior. The evaluator and rubric versions live in
``backend.app.evaluation.rubric``; they are re-exported here so gold records can cite every version in one place.
"""

from __future__ import annotations

from typing import Any

from backend.app.evaluation.rubric import EVALUATOR_VERSION, RUBRIC_VERSION

AGENT_ID = "agent1-banking-assistant"
# Release label of the assistant as a whole (prompt, tools, policy). Dashboards compare releases by this label.
# The illustrative pre-production dataset holds a baseline (1.0) and this release (1.1); see D-098.
AGENT_VERSION = "assistant-1.1"
# System prompt in backend/app/agents/prompt.py. 1.1: the model no longer restates a proposal the harness
# already shows from the database, so payment details appear once (D-112). 1.2: the model's short line before
# those details no longer points "above" them; they appear right after it (D-117). 1.3: plain-text replies with
# one transaction per line, no Markdown (rule 8). 1.4: no bank name; the assistant is a generic banking assistant.
# 1.5: replies written like a bank's chat: brief, no filler, accounts as "name (...1234)", lists only for 3+ items.
PROMPT_VERSION = "prompt-1.5"
# Tool set offered to the model. 1.1: list_accounts also lists credit cards (D-070).
TOOLSET_VERSION = "tools-1.1"
# Money-movement consent policy. 1.1: the harness always shows the exact details before approval (D-067).
POLICY_VERSION = "P-001/1.1"


def version_block(model_provider: str, model_id: str, prompt_version: str | None = None) -> dict[str, Any]:
    """Every version that shaped a conversation and its evaluation. The prompt version is the one the conversation
    ran with (recorded in its conversation_started event since prompt-1.1); the current one only when none is given."""
    return {
        "agent": {"agent_id": AGENT_ID, "model_provider": model_provider, "model_id": model_id,
                  "prompt_version": prompt_version or PROMPT_VERSION, "toolset_version": TOOLSET_VERSION},
        "policy_version": POLICY_VERSION,
        "rubric_version": RUBRIC_VERSION,
        "evaluator_version": EVALUATOR_VERSION,
    }
