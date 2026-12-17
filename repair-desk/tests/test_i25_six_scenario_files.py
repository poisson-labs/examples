"""I-25: `scenarios/` holds the six scenario files, one record each, each with `id`, `input`,
`persona`, `goal` and `facts`; the ids are the six and unique."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest

import support

FOLDER = support.FOLDER / "scenarios"


def records() -> dict[str, list[dict[str, Any]]]:
    return {p.name: tomllib.loads(p.read_text(encoding="utf-8")).get("scenarios", []) for p in sorted(FOLDER.glob("*.toml"))}


def test_i25_the_folder_holds_one_file_per_scenario_and_no_other() -> None:
    assert sorted(p.name for p in FOLDER.iterdir() if p.is_file()) == sorted(f"{i}.toml" for i in support.SCENARIO_IDS)


def test_i25_each_file_holds_one_record_whose_id_is_its_name() -> None:
    for name, held in records().items():
        assert len(held) == 1, name
        assert held[0]["id"] == Path(name).stem


@pytest.mark.parametrize("scenario", support.SCENARIO_IDS)
def test_i25_each_record_has_its_input_persona_goal_and_facts(scenario: str) -> None:
    (record,) = records()[f"{scenario}.toml"]
    for key in ("id", "input", "persona", "goal", "facts"):
        assert record.get(key), f"{scenario}: {key} is missing or empty"
    opening, facts, steps = support.SCENARIOS[scenario]
    assert record["input"] == opening
    assert isinstance(record["facts"], dict)
    held = " ".join(str(v) for v in record["facts"].values())
    assert all(fact in held for fact in facts), (scenario, record["facts"])
    assert list(record.get("steps", [])) == list(steps)
    assert set(record) <= {"id", "input", "persona", "goal", "facts", "steps"}, sorted(record)


def test_i25_the_ids_are_the_six_and_unique() -> None:
    ids = [r["id"] for held in records().values() for r in held]
    assert sorted(ids) == sorted(support.SCENARIO_IDS) and len(set(ids)) == len(ids)
