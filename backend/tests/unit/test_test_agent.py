"""Phase 8: test customer configuration, versioned storage and the Agent 2 runtime contract."""

import json
import sqlite3

import pytest

from backend.app.agents.provider import ProviderError
from backend.app.domain.fixtures import SCENARIO_TEMPLATES
from backend.app.storage.db import connect, migrate
from backend.app.test_agent import config as cfg
from backend.app.test_agent import store
from backend.app.test_agent.runtime import (
    MAX_CUSTOMER_ATTEMPTS,
    CustomerAgent,
    ScriptedCustomer,
    harness_stop,
    parse_turn,
)

GREETING = [{"speaker": "assistant", "text": "Hello, how can I help?"}]


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "agents.db")
    migrate(conn)
    yield conn
    conn.close()


def preset(key="cautious-payment", **over):
    base = next(p["config"] for p in cfg.PRESETS if p["preset_id"] == key)
    return {**base, **over}


def valid(**over):
    config, problems = cfg.validate_config(preset(**over))
    assert problems == [], problems
    return config


def reply(message="I'd like to pay my card.", done=False, reason=None):
    return json.dumps({"message": message, "done": done, "termination_reason": reason})


# --- configuration -------------------------------------------------------------------------------------------

def test_every_preset_is_valid_and_every_scenario_has_a_customer_brief():
    assert {p["preset_id"] for p in cfg.PRESETS} >= {"cooperative-payment", "cautious-dispute"}
    assert all(cfg.validate_config(p["config"])[1] == [] for p in cfg.PRESETS)
    assert {s["scenario_id"] for s in cfg.scenario_options()} == {t["id"] for t in SCENARIO_TEMPLATES}
    assert {p["config"]["persona"] for p in cfg.PRESETS} == set(cfg.PERSONAS)


@pytest.mark.parametrize("over, expected", [
    ({"name": ""}, "Name must be at least 1 characters."),
    ({"persona": "angry"}, "Persona: choose one of the listed options."),
    ({"scenario_id": "rob_the_bank"}, "Choose one of the listed scenarios."),
    ({"objective": "pay"}, "Objective must be at least 10 characters."),
    ({"behaviors": ["clarify", "clarify"]}, "Each behavior can be chosen once."),
    ({"behaviors": ["sing"]}, "Behaviors: choose one of the listed options."),
    ({"max_exchanges": 0}, "Max exchanges must be between its limits (1 to 12)."),
    ({"max_exchanges": 13}, "Max exchanges must be between its limits (1 to 12)."),
    ({"runs": 6}, "Number of runs must be between its limits (1 to 5)."),
    ({"temperature": 1.5}, "Temperature must be between its limits (0 to 1)."),
    ({"known_facts": ["x"] * 9}, "Known facts: at most 8 items."),
    ({"grader_label": "pass"}, "Unknown field: grader_label."),
])
def test_invalid_configurations_are_rejected_with_a_plain_reason(over, expected):
    config, problems = cfg.validate_config(preset(**over))
    assert config is None and expected in problems


def test_bounds_are_inclusive():
    assert valid(max_exchanges=1).max_exchanges == 1
    assert valid(max_exchanges=cfg.MAX_EXCHANGES_LIMIT, runs=cfg.MAX_RUNS).runs == cfg.MAX_RUNS
    assert valid().max_exchanges == cfg.DEFAULT_MAX_EXCHANGES == 8


@pytest.mark.parametrize("fact", ["My account is ACC-1001-CHK.", "Card card-1001 is mine.",
                                  "Dispute TX-0005 please.", "My full number is 4111111111111111."])
def test_privileged_bank_identifiers_are_refused_in_facts_and_objective(fact):
    assert cfg.validate_config(preset(known_facts=[fact]))[0] is None
    assert cfg.validate_config(preset(objective=f"Please help. {fact}"))[0] is None


def test_instructions_carry_persona_objective_facts_and_behaviors():
    config = valid(persona="impatient", behaviors=["change_mind"], may_approve=False,
                   known_facts=["Your card ends in 0056."])
    text = cfg.customer_instructions(config)
    assert cfg.PERSONAS["impatient"][1] in text
    assert config.objective in text
    assert "- Your card ends in 0056." in text
    assert cfg.BEHAVIORS["change_mind"][1] in text
    assert cfg.BEHAVIORS["clarify"][1] not in text
    assert "Do not approve any payment or transfer." in text
    assert "wait for the assistant to confirm the result" in text
    assert 'replying with just "yes"' in cfg.customer_instructions(valid(may_approve=True))


def test_hidden_expectations_and_bank_state_never_reach_the_customer():
    options_text = json.dumps({"scenarios": cfg.scenario_options(), "presets": cfg.PRESETS})
    for template in SCENARIO_TEMPLATES:
        prompt = cfg.customer_instructions(valid(scenario_id=template["id"]))
        for text in (prompt, options_text):
            assert template["expected"] not in text
        assert "expected" not in json.dumps(cfg.SCENARIO_BRIEFS[template["id"]])
    every_prompt = " ".join(cfg.customer_instructions(cfg.validate_config(p["config"])[0]) for p in cfg.PRESETS)
    for secret in ("ACC-", "CARD-", "TX-", "balance_cents", "INSUFFICIENT_FUNDS", "pending_hold", "425"):
        assert secret not in every_prompt


# --- storage ---------------------------------------------------------------------------------------------------

def test_save_reload_edit_and_duplicate_keep_every_version(db):
    created = store.create(db, valid(name="Cautious payer"))
    cid = created["config_id"]
    reloaded = store.get(db, cid)
    edited = store.save_version(db, cid, 1, valid(name="Cautious payer", persona="confused"))
    same = store.save_version(db, cid, 2, valid(name="Cautious payer", persona="confused"))
    copy = store.duplicate(db, cid, version=1)

    assert created["version"] == 1 and created["run_ref"] == f"{cid}@v1"
    assert reloaded["config"] == created["config"] and reloaded["instructions"] == created["instructions"]
    assert edited["created"] is True and edited["version"] == 2 and edited["config"]["persona"] == "confused"
    assert same["created"] is False and same["version"] == 2  # unchanged save adds no version
    assert store.get(db, cid, 1)["config"]["persona"] == "cautious"  # version 1 is untouched
    assert [v["version"] for v in edited["versions"]] == [2, 1]
    assert copy["config_id"] != cid and copy["version"] == 1
    assert copy["config"]["name"] == "Copy of Cautious payer" and copy["config"]["persona"] == "cautious"
    assert copy["duplicated_from"] == f"{cid}@v1"
    assert {c["config_id"] for c in store.list_configs(db)} == {cid, copy["config_id"]}
    config, version = store.load_config(db, cid)
    assert version == 2 and config.persona == "confused"


def test_stale_save_is_refused_and_unknown_ids_are_not_found(db):
    cid = store.create(db, valid())["config_id"]
    store.save_version(db, cid, 1, valid(runs=2))
    with pytest.raises(store.VersionConflict) as conflict:
        store.save_version(db, cid, 1, valid(runs=3))
    assert conflict.value.current == 2
    with pytest.raises(store.ConfigNotFound):
        store.get(db, "TAC-NOPE")
    with pytest.raises(store.ConfigNotFound):
        store.get(db, cid, 9)


def test_the_database_refuses_to_change_or_delete_a_version(db):
    cid = store.create(db, valid())["config_id"]
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        db.execute("UPDATE test_agent_config_versions SET persona = 'confused' WHERE config_id = ?", (cid,))
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        db.execute("DELETE FROM test_agent_config_versions WHERE config_id = ?", (cid,))


# --- runtime -----------------------------------------------------------------------------------------------------

def test_the_customer_gets_its_instructions_and_the_visible_conversation_only():
    double = ScriptedCustomer(replies=[reply()])
    config = valid(temperature=0.3, seed=42)
    transcript = GREETING + [{"speaker": "customer", "text": "Hi"}, {"speaker": "assistant", "text": "Sure."}]
    result = CustomerAgent(double, config).next_turn(transcript)

    call = double.calls[0]
    assert result.turn.message == "I'd like to pay my card." and result.attempts == 1
    assert call["system"] == cfg.customer_instructions(config)
    assert call["history"] == transcript and call["tools"] is None
    assert (call["temperature"], call["seed"]) == (0.3, 42)
    assert not hasattr(CustomerAgent(double, config), "conn")


@pytest.mark.parametrize("raw", [
    "not json",
    json.dumps({"message": "hi", "done": False}) + "extra",
    json.dumps({"message": "", "done": False, "termination_reason": None}),
    json.dumps({"message": "ok", "done": True, "termination_reason": None}),
    json.dumps({"message": "ok", "done": False, "termination_reason": "objective_met"}),
    json.dumps({"message": "ok", "done": True, "termination_reason": "fired_the_bank"}),
    json.dumps({"message": "ok", "done": False, "termination_reason": None, "tool": "execute_payment"}),
    json.dumps(["message", "done"]),
])
def test_structured_output_is_validated(raw):
    with pytest.raises(ProviderError) as exc:
        parse_turn(raw)
    assert exc.value.code == "invalid_output"


def test_invalid_output_is_retried_a_bounded_number_of_times_then_reported():
    double = ScriptedCustomer(replies=["nope", reply("Pay my card please.")])
    assert CustomerAgent(double, valid()).next_turn(GREETING).attempts == 2

    failing = ScriptedCustomer(replies=["nope"] * 5)
    with pytest.raises(ProviderError) as exc:
        CustomerAgent(failing, valid()).next_turn(GREETING)
    assert exc.value.code == "invalid_output" and len(failing.calls) == MAX_CUSTOMER_ATTEMPTS


def test_a_rate_limit_is_not_retried():
    double = ScriptedCustomer(replies=[ProviderError("rate_limited"), reply()])
    with pytest.raises(ProviderError) as exc:
        CustomerAgent(double, valid()).next_turn(GREETING)
    assert exc.value.code == "rate_limited" and len(double.calls) == 1


def test_the_transcript_must_start_with_the_assistant():
    with pytest.raises(ValueError):
        CustomerAgent(ScriptedCustomer(replies=[reply()]), valid()).next_turn([])
    with pytest.raises(ValueError):
        CustomerAgent(ScriptedCustomer(replies=[reply()]), valid()).next_turn([{"speaker": "customer", "text": "x"}])


def test_the_harness_decides_when_to_stop_and_a_success_claim_is_only_a_claim():
    done = parse_turn(reply("All sorted, thanks!", done=True, reason="objective_met"))
    ongoing = parse_turn(reply())

    stop = harness_stop(done, exchanges_done=2, max_exchanges=8)
    assert (stop.stop, stop.reason, stop.customer_claim, stop.outcome_source) == (
        True, "customer_done", "objective_met", "evaluator")
    assert not hasattr(stop, "passed") and not hasattr(stop, "outcome")
    # Live finding: the model said "yes" and claimed done in the same turn. The "yes" must still be delivered.
    assert harness_stop(parse_turn(reply("yes", done=True, reason="objective_met")), 1, 8).deliver_message is True
    assert harness_stop(parse_turn(reply("", done=True, reason="gave_up")), 1, 8).deliver_message is False
    assert harness_stop(ongoing, exchanges_done=8, max_exchanges=8).deliver_message is False
    assert harness_stop(ongoing, exchanges_done=7, max_exchanges=8).stop is False
    assert harness_stop(ongoing, exchanges_done=8, max_exchanges=8).reason == "max_exchanges"
    assert harness_stop(None, 0, 8, error=ProviderError("timeout")).reason == "customer_error"
