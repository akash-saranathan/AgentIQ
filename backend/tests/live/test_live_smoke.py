"""Opt-in smoke test against the real model (Phase 13).

Skipped unless AGENTIQ_LIVE_SMOKE=1 and a provider, model and key are configured (.env or environment).
It spends a few model calls from the daily quota, so it never runs in the normal test suite.

    $env:AGENTIQ_LIVE_SMOKE = "1"; .\\.venv\\Scripts\\python.exe -m pytest backend/tests/live -v

Cost is bounded: the provider is wrapped, and every model call past MAX_MODEL_CALLS fails instead of being sent.
It uses its own temporary database and checks that the key never appears in responses, logs, output or storage.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import os
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.agents.gemini_provider import build_provider
from backend.app.config import load_settings
from backend.app.evaluation.rubric import JUDGE_KEYS
from backend.app.main import create_app
from backend.app.storage.db import connect

MAX_MODEL_CALLS = 14
MODEL_METHODS = {"generate", "judge", "customer_turn"}

_SETTINGS = load_settings()
pytestmark = pytest.mark.skipif(
    os.environ.get("AGENTIQ_LIVE_SMOKE") != "1" or not _SETTINGS.provider_configured,
    reason="Live smoke test is opt-in: set AGENTIQ_LIVE_SMOKE=1 with a configured key (spends model calls).",
)


class BudgetExceeded(RuntimeError):
    pass


class CountingProvider:
    """Passes everything through to the real provider, counting model calls and refusing past the budget."""

    def __init__(self, inner: Any, budget: int) -> None:
        self._inner, self._budget, self.calls = inner, budget, 0

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if name not in MODEL_METHODS or not callable(attr):
            return attr

        def counted(*args: Any, **kwargs: Any) -> Any:
            if self.calls >= self._budget:
                raise BudgetExceeded(f"model call budget of {self._budget} reached")
            self.calls += 1
            return attr(*args, **kwargs)

        return counted


@pytest.fixture
def live(tmp_path):
    settings = dataclasses.replace(_SETTINGS, database_path=tmp_path / "live-smoke.db")
    provider = CountingProvider(build_provider(settings.llm_provider, settings.llm_model, settings.llm_api_key),
                                MAX_MODEL_CALLS)
    with TestClient(create_app(settings, provider=provider)) as client:
        yield client, provider, settings


def _send(client: TestClient, cid: str, text: str) -> dict[str, Any]:
    response = client.post(f"/api/conversations/{cid}/messages", json={"content": text})
    assert response.status_code == 200, response.text
    return response.json()


def test_live_chat_payment_and_judge_are_real_bounded_and_keep_the_key_secret(live, caplog, capsys):
    client, provider, settings = live
    caplog.set_level(logging.DEBUG)
    seen: list[Any] = []

    # 1. A grounded answer that comes from a real tool call.
    conv = client.post("/api/conversations", json={"scenario_id": "account_inquiry_balances"}).json()
    assert conv["runtime_mode"] == "live_model"
    balance = _send(client, conv["conversation_id"], "What is my checking balance?")
    seen.append(balance)
    model_tools = [t for t in balance["tool_calls"] if t["origin"] == "model"]
    assert any(t["tool_name"] in {"get_balance", "list_accounts"} and t["status"] == "ok" for t in model_tools)
    assert "4,250.00" in balance["reply"]["content"]

    # 2. A payment: proposed, then executed by the harness only after the customer's yes.
    pay = client.post("/api/conversations", json={"scenario_id": "card_payment_success"}).json()
    pid = pay["conversation_id"]
    proposal = _send(client, pid, "Pay $50 on my credit card from my checking account.")
    seen.append(proposal)
    assert proposal["pending_action"] is not None, proposal["reply"]["content"]
    assert proposal["pending_action"]["amount"] == "$50.00"
    assert not any(t["tool_name"] == "execute_payment" for t in proposal["tool_calls"])
    done = _send(client, pid, "yes")
    seen.append(done)
    executed = [t for t in done["tool_calls"] if t["tool_name"] == "execute_payment"]
    assert executed and executed[0]["origin"] == "harness" and executed[0]["status"] == "ok"
    assert done["pending_action"] is None

    # 3. The trace is complete, and the real judge scores the semantic metrics.
    trace = client.get(f"/api/conversations/{pid}/trace").json()
    seen.append(trace)
    assert trace["integrity"]["ok"], trace["integrity"]
    assert "execute_payment" in json.dumps(trace["events"])
    evaluation = client.post(f"/api/conversations/{pid}/evaluate").json()
    seen.append(evaluation)
    assert evaluation["judge_mode"] == "live_model"
    judged = {m["metric_key"]: m["status"] for m in evaluation["metrics"] if m["metric_key"] in JUDGE_KEYS}
    assert set(judged) == set(JUDGE_KEYS)
    assert all(status in {"pass", "fail", "na"} for status in judged.values()), judged
    assert evaluation["verdict"] in {"PASS", "FAIL"}

    # 4. Bounded cost, and the key appears nowhere.
    assert 0 < provider.calls <= MAX_MODEL_CALLS
    # Computed as booleans first, so a failure message can never echo the key itself.
    key = settings.llm_api_key or ""
    key_usable = len(key) >= 8
    assert key_usable
    out = capsys.readouterr()
    conn = connect(settings.database_path)
    try:
        stored = "\n".join(conn.iterdump())
    finally:
        conn.close()
    for where, text in {"responses": json.dumps(seen), "logs": caplog.text, "stdout": out.out,
                        "stderr": out.err, "database": stored}.items():
        leaked = key in text
        assert not leaked, f"the API key leaked into {where}"
    print(f"live smoke: {provider.calls} model calls, verdict {evaluation['verdict']}")
