"""I-31: `poisson.toml` passes the lab's loader with no refusal, on poisson-labs 0.1.2 or later.
Without the lab, the file is held to the tables part 1 runs on: the entry, the two models, the
two hosts, the six scenarios as their files hold them, the outcomes, the date symbol and the
sweep."""

from __future__ import annotations

import tomllib
from typing import Any

import pytest

import support
import test_i25_six_scenario_files as scenario_files


def setup() -> dict[str, Any]:
    return tomllib.loads((support.FOLDER / "poisson.toml").read_text(encoding="utf-8"))


def holds(table: dict[str, Any], expected: dict[str, Any], where: str) -> None:
    for key, value in expected.items():
        assert table.get(key) == value, f"{where}.{key}: {table.get(key)!r}"


def test_i31_the_file_names_the_system_entry_and_conversation() -> None:
    doc = setup()
    assert doc["schema"] == "poisson.setup/2"
    holds(doc["system"], {"name": "repair-desk", "id": "repair-desk"}, "system")
    holds(doc["entry"], {"kind": "conversation", "pythonpath": ["src"]}, "entry")
    holds(doc["conversation"], {"turn_target": "repair_desk.turn:reply", "horizon": 8,
                                "simuser_model": "claude-sonnet-5-5", "customer_version": 2}, "conversation")
    assert "repo" not in doc and "commit" not in doc


def test_i31_the_file_names_the_model_capture_and_cap() -> None:
    doc = setup()
    holds(doc["model"], {"client": "openai_agents", "requested": support.MODEL}, "model")
    holds(doc["capture"], {"instrument": ["openai_agents"], "packages": ["openinference-instrumentation-openai-agents==2.5.0"],
                           "content": True}, "capture")
    usd = doc["cap"]["usd"]
    assert isinstance(usd, (int, float)) and not isinstance(usd, bool) and usd > 0


def test_i31_the_file_names_a_host_for_each_models_provider() -> None:
    hosts = {h["name"]: h for h in setup()["hosts"]}
    assert sorted(hosts) == ["anthropic", "openai"]
    holds(hosts["openai"], {"url": "https://api.openai.com", "location": "header", "field": "authorization",
                            "format": "Bearer {key}", "env": "OPENAI_API_KEY"}, "hosts.openai")
    holds(hosts["anthropic"], {"url": "https://api.anthropic.com", "location": "header", "field": "x-api-key",
                               "format": "{key}", "env": "ANTHROPIC_API_KEY"}, "hosts.anthropic")


def test_i31_the_files_scenarios_are_the_scenario_files_records() -> None:
    held = setup()["scenarios"]
    files = {r["id"]: r for records in scenario_files.records().values() for r in records}
    assert [r["id"] for r in held] == list(support.SCENARIO_IDS)
    for record in held:
        for key in ("id", "input", "persona", "goal", "facts", "steps"):
            assert record.get(key) == files[record["id"]].get(key), (record["id"], key)


def test_i31_the_file_names_the_axis_date_symbol_and_sweep() -> None:
    doc = setup()
    holds(doc["axes"]["scenario"], {"type": "categorical", "values": list(support.SCENARIO_IDS)}, "axes.scenario")
    holds(doc["pin"], {"date_symbols": ["repair_desk.clock:today"]}, "pin")
    assert "date" not in doc["pin"]
    holds(doc["sweep"], {"target_id": "repair-desk", "t_unit": "turns", "horizon": 8, "replicates": 30}, "sweep")


@pytest.mark.lab
def test_i31_the_labs_loader_accepts_the_file() -> None:
    from poisson_labs.harness.setup import load_setup

    loaded = load_setup(support.FOLDER / "poisson.toml")
    assert loaded.conversation is not None and loaded.conversation.turn_target == "repair_desk.turn:reply"
    assert [card.id for card in loaded.scenarios] == list(support.SCENARIO_IDS)
    assert len(loaded.rules) == 10
    assert loaded.pin.date_symbols == ("repair_desk.clock:today",)
