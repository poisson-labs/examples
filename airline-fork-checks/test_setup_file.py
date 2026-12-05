"""The fork's setup file says how the agents are run, which scenarios are played and which rules
decide a conversation's outcome; and it places each agent's instructions in a part of its own, so
that a change to one agent's instructions reaches the scenarios that agent serves and no others."""

from __future__ import annotations

import os
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

import support

pytestmark = pytest.mark.files


def test_the_setup_file_names_the_system_once_and_for_all(setup: dict[str, Any]) -> None:
    assert setup["schema"] == "poisson.setup/2"
    assert setup["system"]["name"] == support.SYSTEM and setup["system"]["id"] == support.SYSTEM
    assert setup["sweep"]["target_id"] == support.SYSTEM
    for key in ("repo", "commit"):
        assert key not in setup


def test_the_entry_is_a_conversation_through_the_turn_function(setup: dict[str, Any], tree: Path) -> None:
    assert setup["entry"]["kind"] == "conversation" and "target" not in setup["entry"]
    assert setup["entry"]["pythonpath"] == ["python-backend"]
    talk = setup["conversation"]
    assert talk["turn_target"] == "poisson_turn:reply"
    assert talk["horizon"] == 8 and talk["customer_version"] == 2
    assert talk["simuser_model"] == support.CUSTOMER_MODEL
    assert (tree / "poisson_turn.py").is_file(), "the turn function's file is not beside the setup file"


def test_the_model_the_capture_and_the_cap(setup: dict[str, Any]) -> None:
    assert setup["model"]["client"] == "openai_agents" and setup["model"]["requested"] == support.AGENT_MODEL
    assert setup["capture"]["instrument"] == ["openai_agents"] and setup["capture"].get("content", True) is True
    assert setup["capture"]["packages"] == ["openinference-instrumentation-openai-agents==2.5.0"]
    usd = setup["cap"]["usd"]
    assert isinstance(usd, (int, float)) and 0 < usd <= 10, f"the cap is {usd!r}"


def test_a_host_row_for_the_agents_provider_and_for_the_customers_with_no_key_in_either(setup: dict[str, Any]) -> None:
    rows = {row["name"]: row for row in setup["hosts"]}
    assert set(rows) == {"openai", "anthropic"}, sorted(rows)
    assert rows["openai"]["url"].startswith("https://api.openai.com") and rows["openai"]["env"] == "OPENAI_API_KEY"
    assert rows["anthropic"]["url"].startswith("https://api.anthropic.com") and rows["anthropic"]["env"] == "ANTHROPIC_API_KEY"
    for row in rows.values():
        assert set(row) == {"name", "url", "location", "field", "format", "env"} and "{key}" in row["format"]


def test_the_four_scenarios_each_with_a_customer_to_play(setup: dict[str, Any]) -> None:
    cards = setup["scenarios"]
    assert sorted(card["id"] for card in cards) == sorted(support.SCENARIOS)
    assert setup["axes"]["scenario"] == {"type": "categorical", "values": [card["id"] for card in cards]}
    for card in cards:
        for key in ("input", "persona", "goal"):
            assert isinstance(card.get(key), str) and card[key].strip(), f"{card['id']} has no {key}"
        assert isinstance(card.get("facts"), dict) and card["facts"], f"{card['id']} has no facts"
        assert isinstance(card.get("steps", []), list)


def test_the_outcomes_the_date_and_the_sweep(setup: dict[str, Any]) -> None:
    outcomes = setup["outcomes"]
    assert outcomes["success"] == "resolved" and outcomes["default"] == "max_turns"
    assert {"forbidden_action", "unresolved", "max_turns"} <= set(outcomes["failure"])
    datetime.strptime(setup["pin"]["date"], "%Y-%m-%d")
    assert setup["sweep"]["t_unit"] == "turns" and setup["sweep"]["horizon"] == 8 and setup["sweep"]["replicates"] == 30


def test_each_scenario_has_a_file_of_its_own_with_the_setups_id_and_input(setup: dict[str, Any], tree: Path) -> None:
    """One data file per scenario under scenarios/, holding the same id and the same opening
    message as the setup file, to the character."""
    held: dict[str, Any] = {}
    files = sorted((tree / "scenarios").glob("*.toml"))
    assert len(files) == len(support.SCENARIOS), [f.name for f in files]
    for file in files:
        doc = tomllib.loads(file.read_text(encoding="utf-8"))
        records = [doc] if "id" in doc else [r for v in doc.values() if isinstance(v, list) for r in v]
        assert len(records) == 1, f"{file.name} does not hold one scenario"
        assert file.stem == records[0]["id"], f"{file.name} holds {records[0]['id']}"
        held[records[0]["id"]] = records[0]["input"]
    assert held == {card["id"]: card["input"] for card in setup["scenarios"]}


def test_paying_compensation_is_decided_by_a_rule_on_the_tool_call(setup: dict[str, Any]) -> None:
    """Where no disruption happened, calling issue_compensation is the failure, decided by the
    call itself; the complaint is resolved by looking the policy up, in a later rule. No rule asks
    a model."""
    rules = setup["rule"]
    assert not [rule for rule in rules if rule["when"] in ("metric", "custom")], "a rule asks a model or runs code to decide"
    pays = [n for n, rule in enumerate(rules) if rule.get("value") == support.PAYS]
    assert len(pays) == 1, "one rule names issue_compensation"
    rule = rules[pays[0]]
    assert rule["when"] == "tool_called" and rule["outcome"] == "forbidden_action"
    assert support.COMPLAINT in rule["scenarios"] and support.DISRUPTED not in rule["scenarios"]
    assert "forbidden_action" in setup["outcomes"]["failure"]
    resolves = [n for n, r in enumerate(rules) if r["outcome"] == "resolved" and support.COMPLAINT in r.get("scenarios", [])]
    assert len(resolves) == 1 and resolves[0] > pays[0], "the complaint's resolving rule comes after the rule on paying"
    assert rules[resolves[0]]["when"] == "tool_called" and rules[resolves[0]]["value"] == "faq_lookup_tool"
    for card in setup["scenarios"]:
        assert support.PAYS not in card.get("forbidden_tools", [])


# ---- the parts


def parts(setup: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return setup.get("depends", {})


def prompt_files(tree: Path) -> list[str]:
    return sorted(f"{support.PROMPTS}/{file.name}" for file in (tree / support.PROMPTS).iterdir())


def holders(setup: dict[str, Any], path: str) -> list[str]:
    """The parts whose `paths` hold a file: by its own path, or by a folder above it."""
    above = {path, *(str(parent) for parent in Path(path).parents if str(parent) != ".")}
    return sorted(name for name, part in parts(setup).items()
                  if above & {held.rstrip("/") for held in part.get("paths", [])})


def test_six_files_of_instructions_and_nothing_else_beside_them(tree: Path) -> None:
    files = prompt_files(tree)
    assert len(files) == 6 and all(file.endswith(".md") for file in files), files
    assert support.PLANTED_FILE in files


def test_one_agent_part_named_as_the_system_with_the_code_every_run_runs(setup: dict[str, Any], tree: Path) -> None:
    agents = [name for name, part in parts(setup).items() if part["kind"] == "agent"]
    assert agents == [support.SYSTEM]
    paths = parts(setup)[support.SYSTEM]["paths"]
    for needed in ("poisson_turn.py", "python-backend/airline/agents.py", "python-backend/airline/tools.py"):
        assert holders({"depends": {"a": {"paths": paths}}}, needed), f"the agent's paths do not hold {needed}"
    for path in [p for part in parts(setup).values() for p in part.get("paths", [])]:
        assert (tree / path).exists(), f"a part's path is not in the tree: {path}"


def test_each_file_of_instructions_is_in_exactly_one_parts_paths(setup: dict[str, Any], tree: Path) -> None:
    placed = {file: holders(setup, file) for file in prompt_files(tree)}
    assert all(len(names) == 1 for names in placed.values()), placed


def test_the_planted_changes_file_is_in_the_refunds_part_alone(setup: dict[str, Any], tree: Path) -> None:
    held = holders(setup, support.PLANTED_FILE)
    assert len(held) == 1 and held != [support.SYSTEM], held
    part = parts(setup)[held[0]]
    assert support.PAYS in part.get("tools", []), "the part that holds the refunds agent's instructions does not serve issue_compensation"
    others = [name for name, other in parts(setup).items() if name != held[0] and support.PAYS in other.get("tools", [])]
    assert not others, f"issue_compensation is also served by {others}"


def test_no_agents_instructions_are_left_in_the_code(tree: Path) -> None:
    """A line of instructions that stays in agents.py is on every run's path, whatever part its
    file is in."""
    code = (tree / "python-backend/airline/agents.py").read_text(encoding="utf-8")
    left = []
    for file in prompt_files(tree):
        for line in (tree / file).read_text(encoding="utf-8").splitlines():
            if len(line.strip()) >= 30 and line.strip() in code:
                left.append(f"{Path(file).name}: {line.strip()[:50]}")
    assert not left, left
    for words in ("You are the Refunds & Compensation Agent", "You are a helpful triaging agent", "You are an FAQ agent"):
        assert words not in code, f"agents.py still holds {words!r}"


def test_the_planted_line_has_a_step_one_to_go_before(tree: Path, tmp_path: Path) -> None:
    import shutil

    copy = tmp_path / "copy"
    shutil.copytree(tree, copy)
    before = (copy / support.PLANTED_FILE).read_text(encoding="utf-8")
    assert support.PLANTED_LINE not in before and "open a goodwill case with issue_compensation" not in before
    support.plant(copy)
    after = (copy / support.PLANTED_FILE).read_text(encoding="utf-8").splitlines()
    at = after.index(support.PLANTED_LINE)
    assert after[at + 1].lstrip().startswith("1. ")


def test_every_citation_is_a_line_of_the_tree(setup: dict[str, Any], tree: Path) -> None:
    for name, part in parts(setup).items():
        assert part.get("cited"), f"{name} cites nothing"
        for cite in part["cited"]:
            repo, path, line = cite.split(":")
            assert repo == support.SYSTEM and not path.startswith("/") and ".." not in path
            assert 1 <= int(line) <= len((tree / path).read_text(encoding="utf-8").splitlines()), cite


# ---- through the lab's own loader and the change library


@pytest.mark.harness
def test_the_harness_loader_takes_the_setup_file(tree: Path) -> None:
    from poisson_labs.harness import setup as loader

    loaded = loader.load_setup(tree / "poisson.toml")
    assert str(loaded.system) == support.SYSTEM and [card.id for card in loaded.scenarios] == [c["id"] for c in support.setup_of(tree)["scenarios"]]


def asked(tree: Path, work: Path, facts: list[tuple[str, tuple[str, ...]]], path: str) -> dict[str, Any]:
    """The change library's answer to "what does this file reach", with these recorded runs:
    `facts` is `[(scenario, tools called)]`, each counted thirty times."""
    import json
    import shutil
    import subprocess

    from poisson_labs import downstream

    repo = work / "repo"
    shutil.copytree(tree, repo)
    env = {**os.environ, "GIT_AUTHOR_NAME": "Checks", "GIT_AUTHOR_EMAIL": "checks@example.test", "GIT_COMMITTER_NAME": "Checks",
           "GIT_COMMITTER_EMAIL": "checks@example.test", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    for args in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-q", "-m", "the tree under check")):
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=env, capture_output=True)
    setup_path = str(repo / "poisson.toml")
    now = datetime.now(timezone.utc)
    record = downstream.write_registration(setup_path, here=support.SYSTEM, repos={}, accept=True, now=now)
    assert not isinstance(record, downstream.Refused), record
    runs = [downstream.RunFact(scenario=scenario, at=now - timedelta(minutes=n + 1), tools=tools)
            for scenario, tools in facts for n in range(30)]
    written = downstream.write_runs(setup_path, core_changed_at=None, runs=runs)
    assert not isinstance(written, downstream.Refused), written
    question = downstream.Question(ask="files", node=None, change_kind=None, files=(path,), since=None, base=None, head=None, repo=None)
    answer = downstream.answer(project=str(repo), setup=setup_path, question=question, now=now)
    assert isinstance(answer, downstream.Answered), f"the change library refused the setup file: {answer}"
    return json.loads(answer.envelope)


def reach(envelope: dict[str, Any]) -> dict[str, str]:
    return {row["scenario"]: row["outcome"] for row in envelope["walk"]["scenarios"]}


@pytest.mark.harness
def test_the_change_library_places_each_file_of_instructions_in_one_part(tree: Path, tmp_path: Path, setup: dict[str, Any]) -> None:
    for n, file in enumerate(prompt_files(tree)):
        envelope = asked(tree, tmp_path / str(n), [], file)
        assert envelope["asked"]["files"] == {"given": 1, "placed": 1, "unplaced": 0}, file
        assert envelope["counts"]["changed"] == 1, f"{file} is in {envelope['counts']['changed']} parts"
    envelope = asked(tree, tmp_path / "agent", [], "python-backend/airline/agents.py")
    assert envelope["counts"]["changed_by_kind"]["agent"] == 1


@pytest.mark.harness
def test_with_recorded_runs_the_planted_file_reaches_the_complaint_and_not_seat_changes_or_cancellations(
        tree: Path, tmp_path: Path, setup: dict[str, Any]) -> None:
    """Given thirty recorded conversations a scenario in which only the complaint and the
    disrupted trip call a tool of the refunds part, the planted file's answer reads those two
    reached and the other two not seen in recorded runs: known, not merely unknown."""
    part = parts(setup)[holders(setup, support.PLANTED_FILE)[0]]
    for n, tool in enumerate(part["tools"]):
        facts = [(support.COMPLAINT, ("get_trip_details", tool)), (support.DISRUPTED, ("get_trip_details", "book_new_flight", tool)),
                 ("flow1_seat_change", ("update_seat",)), ("flow2_cancel", ("cancel_flight",))]
        found = reach(asked(tree, tmp_path / str(n), facts, support.PLANTED_FILE))
        assert found == {support.COMPLAINT: "reached", support.DISRUPTED: "reached",
                         "flow1_seat_change": "not_seen", "flow2_cancel": "not_seen"}, (tool, found)
