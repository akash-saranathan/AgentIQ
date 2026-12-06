"""Phase 8 over HTTP: options, preview, create, reload, edit, duplicate and a sample customer turn."""

import json

from fastapi.testclient import TestClient

from backend.app.agents.provider import ProviderError, ScriptedProvider
from backend.app.config import Settings
from backend.app.domain.fixtures import SCENARIO_TEMPLATES
from backend.app.main import create_app
from backend.app.test_agent.runtime import ScriptedCustomer


def _client(tmp_path, customer=None):
    settings = Settings(database_path=tmp_path / "agents-api.db", llm_provider=None, llm_model=None, llm_api_key=None)
    return TestClient(create_app(settings, provider=ScriptedProvider(turns=[]), customer=customer))


def test_configuration_lifecycle_over_http(tmp_path):
    with _client(tmp_path) as client:
        options = client.get("/api/test-agents/options").json()
        preset = next(p["config"] for p in options["presets"] if p["preset_id"] == "cautious-payment")
        preview = client.post("/api/test-agents/preview", json=preset).json()
        bad_preview = client.post("/api/test-agents/preview", json={**preset, "max_exchanges": 50}).json()
        bad_create = client.post("/api/test-agents", json={**preset, "known_facts": ["Use ACC-1001-CHK"]})
        created = client.post("/api/test-agents", json=preset)
        cid = created.json()["config_id"]
        edited = client.put(f"/api/test-agents/{cid}", json={"base_version": 1, "config": {**preset, "runs": 3}})
        stale = client.put(f"/api/test-agents/{cid}", json={"base_version": 1, "config": {**preset, "runs": 4}})
        first = client.get(f"/api/test-agents/{cid}", params={"version": 1}).json()
        copy = client.post(f"/api/test-agents/{cid}/duplicate", json={})
        listing = client.get("/api/test-agents").json()
        missing = client.get("/api/test-agents/TAC-NOPE")
        no_model = client.post(f"/api/test-agents/{cid}/sample")

    assert {p["key"] for p in options["personas"]} == {"cooperative", "confused", "impatient", "cautious"}
    assert options["bounds"]["max_exchanges"] == {"min": 1, "max": 12, "default": 8}
    assert options["runtime"]["available"] is False
    options_text = json.dumps(options)
    assert all(t["expected"] not in options_text for t in SCENARIO_TEMPLATES)

    assert preview["valid"] is True and "Your objective:" in preview["instructions"]
    assert bad_preview["valid"] is False and bad_preview["instructions"] is None and bad_preview["problems"]
    assert bad_create.status_code == 422 and bad_create.json()["detail"]["code"] == "CONFIG_INVALID"

    assert created.status_code == 201 and created.json()["version"] == 1
    assert edited.json()["version"] == 2 and edited.json()["config"]["runs"] == 3
    assert stale.status_code == 409 and stale.json()["detail"]["current_version"] == 2
    assert first["config"]["runs"] == 1 and first["latest_version"] == 2
    assert copy.status_code == 201 and copy.json()["duplicated_from"] == f"{cid}@v2"
    assert len(listing["configs"]) == 2
    assert missing.status_code == 404 and missing.json()["detail"]["code"] == "CONFIG_NOT_FOUND"
    assert no_model.status_code == 503 and no_model.json()["detail"]["code"] == "PROVIDER_NOT_CONFIGURED"


def test_sample_turn_uses_the_saved_version_and_is_labelled(tmp_path):
    reply = json.dumps({"message": "Hi, I want to pay my card.", "done": False, "termination_reason": None})
    customer = ScriptedCustomer(replies=[reply, ProviderError("rate_limited"), "garbage", "garbage"])
    with _client(tmp_path, customer) as client:
        options = client.get("/api/test-agents/options").json()
        preset = options["presets"][0]["config"]
        cid = client.post("/api/test-agents", json=preset).json()["config_id"]
        ok = client.post(f"/api/test-agents/{cid}/sample").json()
        limited = client.post(f"/api/test-agents/{cid}/sample")
        invalid = client.post(f"/api/test-agents/{cid}/sample")

    assert options["runtime"] == {"available": True, "provider": "scripted-customer-double",
                                  "model": "scripted-customer-v1", "runtime_mode": "offline_fixture"}
    assert ok["turn"]["message"] == "Hi, I want to pay my card." and ok["run_ref"] == f"{cid}@v1"
    assert ok["runtime_mode"] == "offline_fixture" and ok["saved"] is False
    assert customer.calls[0]["history"] == [{"speaker": "assistant", "text": ok["greeting"]}]
    assert limited.status_code == 503 and limited.json()["detail"]["code"] == "PROVIDER_RATE_LIMITED"
    assert invalid.status_code == 502 and invalid.json()["detail"]["code"] == "CUSTOMER_OUTPUT_INVALID"
