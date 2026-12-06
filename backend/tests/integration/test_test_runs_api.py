"""Phase 9 over HTTP: start a batch, stream a run's events (SSE), reconnect without duplicates, stop."""

import json
import time

from fastapi.testclient import TestClient

from backend.app.agents.provider import ScriptedProvider
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.test_agent import config as cfg


def _client(tmp_path):
    settings = Settings(database_path=tmp_path / "runs-api.db", llm_provider=None, llm_model=None, llm_api_key=None)
    return TestClient(create_app(settings, provider=None))


def _sse(client, url, headers=None):
    events = []
    with client.stream("GET", url, headers=headers or {}) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        block = {}
        for line in response.iter_lines():
            if line.startswith("id: "):
                block["id"] = line[4:]
            elif line.startswith("event: "):
                block["event"] = line[7:]
            elif line.startswith("data: "):
                block["data"] = json.loads(line[6:])
            elif line == "" and block:
                events.append(block)
                block = {}
    return events


def _wait(client, batch_id, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        view = client.get(f"/api/test-runs/batches/{batch_id}").json()
        if view["finished"] == view["requested_runs"]:
            return view
        time.sleep(0.1)
    raise AssertionError("batch did not finish")


def _config(client):
    preset = next(p["config"] for p in cfg.PRESETS if p["preset_id"] == "cooperative-payment")
    return client.post("/api/test-agents", json=preset).json()["config_id"]


def test_offline_batch_streams_replays_and_links_over_http(tmp_path):
    with _client(tmp_path) as client:
        options = client.get("/api/test-runs/options").json()
        cid = _config(client)
        live = client.post("/api/test-runs", json={"config_id": cid, "runs": 1, "run_mode": "live_model"})
        started = client.post("/api/test-runs", json={"config_id": cid, "runs": 2, "run_mode": "offline_fixture"})
        batch = started.json()
        run_id = batch["runs"][0]["id"]
        streamed = _sse(client, f"/api/test-runs/{run_id}/events")
        view = _wait(client, batch["batch_id"])
        resumed = _sse(client, f"/api/test-runs/{run_id}/events", headers={"Last-Event-ID": streamed[2]["id"]})
        after_param = _sse(client, f"/api/test-runs/{run_id}/events?after=4")
        # A browser reconnect keeps the old ?after= and adds Last-Event-ID: the later point wins.
        reconnect = _sse(client, f"/api/test-runs/{run_id}/events?after=1", headers={"Last-Event-ID": f"{run_id}:5"})
        detail = client.get(f"/api/test-runs/{run_id}").json()
        listing = client.get("/api/test-runs/batches").json()
        trace = client.get(f"/api/conversations/{detail['conversation_id']}/trace")
        missing = client.get("/api/test-runs/RUN-NOPE")
        bad = client.post("/api/test-runs", json={"config_id": cid, "runs": 9})

    assert options["live_available"] is False and options["offline_scenarios"] == [
        "card_payment_insufficient_funds", "card_payment_success"]
    assert live.status_code == 503 and live.json()["detail"]["code"] == "PROVIDER_NOT_CONFIGURED"
    assert started.status_code == 202 and batch["requested_runs"] == 2 and batch["concurrency"] == 2

    kinds = [e["event"] for e in streamed]
    assert kinds[0] == "run_started" and kinds[-1] == "run_terminal"
    assert {"message", "tool_started", "tool_finished", "evaluation_started", "evaluation_finished"} <= set(kinds)
    assert [e["id"] for e in streamed] == [f"{run_id}:{i}" for i in range(1, len(streamed) + 1)]
    assert [e["id"] for e in resumed] == [e["id"] for e in streamed[3:]]  # no duplicates after reconnect
    assert [e["id"] for e in after_param] == [e["id"] for e in streamed[4:]]
    assert [e["id"] for e in reconnect] == [e["id"] for e in streamed[5:]]

    assert view["counts"]["completed"] == 2 and view["verdicts"]
    assert [e["id"] for e in detail["events"]] == [e["id"] for e in streamed]
    assert detail["evaluation_id"] and detail["run_ref"] == f"{cid}@v1"
    assert listing["batches"][0]["batch_id"] == batch["batch_id"]
    assert trace.status_code == 200
    assert missing.status_code == 404 and missing.json()["detail"]["code"] == "RUN_NOT_FOUND"
    assert bad.status_code == 422


def test_stop_endpoints(tmp_path):
    with _client(tmp_path) as client:
        cid = _config(client)
        # Hold the workers so the runs stay queued, then stop the batch.
        client.app.state.run_executor.submit = lambda run_ids: None
        batch = client.post("/api/test-runs", json={"config_id": cid, "runs": 2, "run_mode": "offline_fixture"}).json()
        stopped_one = client.post(f"/api/test-runs/{batch['runs'][0]['id']}/stop").json()
        stopped_all = client.post(f"/api/test-runs/batches/{batch['batch_id']}/stop").json()
        streamed = _sse(client, f"/api/test-runs/{batch['runs'][1]['id']}/events")
        missing = client.post("/api/test-runs/batches/BATCH-NOPE/stop")

    assert (stopped_one["status"], stopped_one["stop_reason"]) == ("stopped", "cancelled")
    assert stopped_all["counts"]["stopped"] == 2 and stopped_all["finished"] == 2
    assert [e["event"] for e in streamed] == ["run_terminal"]
    assert missing.status_code == 404


def test_live_run_uses_the_injected_models(tmp_path):
    reply = json.dumps({"message": "", "done": True, "termination_reason": "gave_up"})
    from backend.app.test_agent.runtime import ScriptedCustomer
    settings = Settings(database_path=tmp_path / "live.db", llm_provider=None, llm_model=None, llm_api_key=None)
    app = create_app(settings, provider=ScriptedProvider(turns=[]), customer=ScriptedCustomer(replies=[reply]))
    with TestClient(app) as client:
        cid = _config(client)
        batch = client.post("/api/test-runs", json={"config_id": cid, "runs": 1}).json()
        view = _wait(client, batch["batch_id"])
    run = view["runs"][0]
    assert batch["run_mode"] == "live_model"
    assert (run["status"], run["stop_reason"], run["customer_claim"]) == ("completed", "customer_done", "gave_up")


class _SlowCustomer:
    """Customer double that takes a moment per turn, so the stream polls many times while the run is in progress."""

    def __init__(self, replies, delay_s=0.3):
        from backend.app.test_agent.runtime import ScriptedCustomer
        self._inner, self._delay = ScriptedCustomer(replies=replies), delay_s
        self.name, self.model, self.runtime_mode = "slow-double", "slow-v1", "offline_fixture"

    def customer_turn(self, **kwargs):
        time.sleep(self._delay)
        return self._inner.customer_turn(**kwargs)


async def _each_step_on_a_new_thread(iterator):
    """Like Starlette's iterate_in_threadpool, but every step runs on a fresh thread, as can happen under load."""
    import asyncio
    import threading
    done = object()
    while True:
        box = {}
        worker = threading.Thread(target=lambda: box.update(item=next(iterator, done)))
        worker.start()
        await asyncio.to_thread(worker.join)
        if box["item"] is done:
            return
        yield box["item"]


def test_stream_of_a_run_in_progress_delivers_every_event_to_the_end(tmp_path, monkeypatch):
    # Regression: the stream once kept one SQLite connection across polls, while Starlette ran each step of a sync
    # generator on whichever worker thread was free; under load, a run still in progress crashed the stream part way.
    import starlette.responses
    from backend.app.agents.provider import ModelTurn
    monkeypatch.setattr(starlette.responses, "iterate_in_threadpool", _each_step_on_a_new_thread)
    turn = lambda text, done=False: json.dumps({"message": text, "done": done,  # noqa: E731
                                                "termination_reason": "objective_met" if done else None})
    customer = _SlowCustomer([turn("I'd like to pay my card."), turn("$500 please."), turn("", done=True)])
    agent = ScriptedProvider(turns=[ModelTurn(text="How much would you like to pay?"), ModelTurn(text="Noted.")])
    settings = Settings(database_path=tmp_path / "slow.db", llm_provider=None, llm_model=None, llm_api_key=None)
    with TestClient(create_app(settings, provider=agent, customer=customer)) as client:
        cid = _config(client)
        batch = client.post("/api/test-runs", json={"config_id": cid, "runs": 1}).json()
        run_id = batch["runs"][0]["id"]
        streamed = _sse(client, f"/api/test-runs/{run_id}/events")
        stored = client.get(f"/api/test-runs/{run_id}").json()

    assert stored["status"] == "completed"
    assert streamed[-1]["event"] == "run_terminal"
    assert [e["id"] for e in streamed] == [e["id"] for e in stored["events"]]
