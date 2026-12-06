from fastapi.testclient import TestClient

from backend.app.agents.provider import ScriptedProvider
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.storage.db import connect
from backend.tests.integration.test_gold_api import _submit


def _client(tmp_path):
    settings = Settings(database_path=tmp_path / "reset.db", llm_provider=None, llm_model=None, llm_api_key=None)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=[]))), settings.database_path


def _rows(path):
    conn = connect(path)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name != 'schema_migrations'")]
        return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        conn.close()


def test_reset_needs_the_confirmation_word(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        assert client.post("/api/demo/reset").status_code == 422
        assert client.post("/api/demo/reset", json={"confirm": "yes"}).status_code == 422
        assert client.post("/api/demo/reset", json={"confirm": "RESET", "extra": 1}).status_code == 422


def test_reset_removes_every_record_keeps_the_schema_and_the_demo_rebuilds(tmp_path):
    client, path = _client(tmp_path)
    with client:
        client.post("/api/review/seed")
        cid = client.get("/api/review/cases").json()["cases"][0]["conversation_id"]
        submitted = _submit(client, cid)
        assert client.post(f"/api/review/cases/{cid}/approve", json={"base_revision": submitted["revision"]}).status_code == 200
        presets = client.get("/api/test-agents/options").json()["presets"]
        assert client.post("/api/test-agents", json={**presets[0]["config"], "name": "Reset me"}).status_code in (200, 201)
        before = _rows(path)
        assert before["gold_records"] == 1 and before["test_agent_config_versions"] == 1 and before["conversations"] == 3

        out = client.post("/api/demo/reset", json={"confirm": "RESET"})
        assert out.status_code == 200 and out.json()["total"] == sum(before.values())
        assert set(_rows(path).values()) == {0}
        assert client.get("/api/health").json()["database"]["schema_version"] >= 10

        # The fixtures come back on the next visit, exactly as on a new database.
        assert len(client.post("/api/review/seed").json()["created"]) == 3
        assert client.get("/api/gold").json()["records"] == []

    # Append-only records are protected again after the reset.
    conn = connect(path)
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
        assert {"gold_records_no_update", "gold_records_no_delete", "test_agent_config_versions_no_update",
                "test_agent_config_versions_no_delete"} <= names
    finally:
        conn.close()


def test_reset_is_refused_while_a_run_is_in_progress(tmp_path):
    client, path = _client(tmp_path)
    with client:
        conn = connect(path)
        try:
            # A run left "running" (its batch and config are not needed for this check, so references are off).
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute("INSERT INTO test_batches (id, config_id, config_version, run_mode, requested_runs, concurrency, "
                         "created_at) VALUES ('BATCH-1', 'TAC-1', 1, 'offline_fixture', 1, 1, 't')")
            conn.execute("INSERT INTO test_runs (id, batch_id, position, config_id, config_version, scenario_id, run_mode, "
                         "status, created_at) VALUES ('RUN-1', 'BATCH-1', 1, 'TAC-1', 1, 'card_payment_success', "
                         "'offline_fixture', 'running', 't')")
        finally:
            conn.close()
        refused = client.post("/api/demo/reset", json={"confirm": "RESET"})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "RUNS_ACTIVE"
    assert "1 test run is still in progress" in refused.json()["detail"]["message"]
    assert _rows(path)["test_runs"] == 1  # nothing was deleted
