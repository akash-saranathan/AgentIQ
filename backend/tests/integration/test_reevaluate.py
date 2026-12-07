"""Re-evaluating the illustrative data with new logic is explicit, keeps every earlier result, calls no model, and
leaves executed runs alone (Phase 15, D-124)."""

from fastapi.testclient import TestClient

from backend.app.analytics import seed_preprod as sp
from backend.app.analytics.reevaluate import stale_seeded
from backend.app.config import load_settings
from backend.app.main import create_app
from backend.app.storage.db import connect, migrate


def test_seeded_data_is_reevaluated_on_request_and_older_results_are_kept(tmp_path):
    path = tmp_path / "re.db"
    conn = connect(path)
    migrate(conn)
    cases = [c for c in sp.plan() if c.defect in (None, "wrong_amount", "skipped_check")][:6]
    ids = [sp.build_case(conn, c) for c in cases]
    # As if they had been scored by the earlier logic; one stands for an executed test run.
    executed = sp.build_case(conn, [c for c in sp.plan() if c.defect is None][10])
    conn.execute("UPDATE evaluations SET evaluator_version = 'eval-1.0', rubric_version = 'rubric-1.0'")
    conn.execute("UPDATE analytics_cases SET source = 'executed' WHERE conversation_id = ?", (executed,))
    before = {i: [r[0] for r in conn.execute("SELECT id FROM evaluations WHERE conversation_id = ?", (i,))] for i in ids}
    conn.close()

    settings = load_settings({"DATABASE_PATH": str(path), "LLM_OFFLINE": "1"})
    with TestClient(create_app(settings)) as client:
        status = client.get("/api/analytics/evaluation-versions").json()
        assert status["older_seeded"] == 6 and status["older_executed"] == 1
        assert status["current"]["evaluator_version"] == "eval-2.0"
        assert client.get("/api/analytics/preprod").json()["evaluation_versions"]["older_seeded"] == 6
        result = client.post("/api/analytics/reevaluate-seeded").json()
        assert result["reevaluated"] == 6 and result["older_seeded"] == 0
        assert result["older_executed"] == 1  # an executed run is never re-judged without the live model
        assert client.post("/api/analytics/reevaluate-seeded").json()["reevaluated"] == 0  # nothing left to do

    conn = connect(path)
    try:
        assert stale_seeded(conn) == []
        for i in ids:
            rows = conn.execute("SELECT id, version, evaluator_version FROM evaluations WHERE conversation_id = ? "
                                "ORDER BY version", (i,)).fetchall()
            assert [r["id"] for r in rows][:len(before[i])] == before[i]  # the earlier result is still there
            assert rows[-1]["evaluator_version"] == "eval-2.0" and rows[0]["evaluator_version"] == "eval-1.0"
            assert conn.execute("SELECT judge_mode FROM evaluations WHERE id = ?", (rows[-1]["id"],)).fetchone()[0] \
                == "offline_fixture"  # the seeded judge reply, not a model
    finally:
        conn.close()
