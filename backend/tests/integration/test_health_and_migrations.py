from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.storage.db import connect, migrate


def _settings(tmp_path, **overrides):
    values = dict(
        database_path=tmp_path / "test.db",
        llm_provider=None,
        llm_model=None,
        llm_api_key=None,
    )
    values.update(overrides)
    return Settings(**values)


def test_migrations_apply_once_and_are_idempotent(tmp_path):
    conn = connect(tmp_path / "m.db")
    try:
        assert migrate(conn) == ["0001_foundation", "0002_banking_domain", "0003_conversations", "0004_trace_events", "0005_evaluations", "0006_annotations", "0007_gold", "0008_test_agents", "0009_test_runs", "0010_analytics", "0011_indexes", "0012_evaluation_details", "0013_annotation_consistency"]
        assert migrate(conn) == []
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"schema_migrations", "app_meta"} <= tables
    finally:
        conn.close()


def test_health_reports_ok_with_migrated_db_and_no_provider(tmp_path):
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == {"reachable": True, "schema_version": 13, "error": None}
    assert body["provider"] == {"configured": False, "provider": None, "model": None}


def test_health_never_returns_api_key(tmp_path):
    secret = "super-secret-test-value-123"
    settings = _settings(
        tmp_path, llm_provider="gemini", llm_model="test-model", llm_api_key=secret
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["provider"]["configured"] is True
    assert secret not in response.text


def test_health_degraded_when_database_path_is_unusable(tmp_path):
    # A path whose parent is a file cannot be created, so the DB is unreachable.
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    app = create_app(_settings(tmp_path, database_path=blocker / "db.sqlite"), run_migrations=False)
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["reachable"] is False
    assert body["database"]["error"]
