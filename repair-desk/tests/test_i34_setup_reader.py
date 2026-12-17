"""I-34: the lab's setup reader (`poisson_labs.setup`, read only, no server) finds in the folder
one entry, `repair_desk.turn:reply`, of kind conversation, with `pythonpath = ["src"]`; the
`openai_agents` client; the model `gpt-5.2`, citing the line of `agents.py` that binds `MODEL`;
the six tools; the six scenarios, each cited inside its own file; that the conversations can be
recorded; and nothing missing but the outcome rules, which it cannot read from the code.

The reader finds the package root from `turn.py`'s imports, so they are absolute; that is held
without the lab too."""

from __future__ import annotations

import ast
import shutil
import tomllib
from pathlib import Path
from typing import Any

import pytest

import support

COPIED = shutil.ignore_patterns(".git", ".venv", "venv", ".poisson", "__pycache__", ".pytest_cache", "*.egg-info", "build", "dist")


def test_i34_turn_imports_are_absolute() -> None:
    tree = ast.parse((support.PACKAGE / "turn.py").read_text(encoding="utf-8"))
    relative = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level > 0]
    assert not relative, f"relative imports in turn.py at lines {relative}"
    assert any(isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("repair_desk") for n in ast.walk(tree))


def propose(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    from poisson_labs import setup as reader

    folder = tmp_path / "repair-desk"
    shutil.copytree(support.FOLDER, folder, ignore=COPIED)
    (folder / "poisson.toml").unlink()
    return folder, reader.propose(str(folder))


def proposal(found: dict[str, Any]) -> dict[str, Any]:
    return tomllib.loads("\n".join(line.split("# confirm")[0].rstrip() for line in found["text"].splitlines()))


def block(found: dict[str, Any], name: str) -> dict[str, Any]:
    return next(b for b in found["blocks"] if b["block"] == name)


def findings(found: dict[str, Any], name: str, what: str) -> list[dict[str, Any]]:
    return [f for f in block(found, name)["findings"] if f["what"] == what]


def model_line() -> int:
    lines = (support.PACKAGE / "agents.py").read_text(encoding="utf-8").splitlines()
    return next(i for i, line in enumerate(lines, 1) if line.startswith("MODEL"))


@pytest.mark.lab
def test_i34_the_reader_finds_the_entry_client_model_and_tools(tmp_path: Path) -> None:
    _, found = propose(tmp_path)
    entries = findings(found, "system", "entry")
    assert [e["value"] for e in entries] == ["repair_desk.turn:reply"]
    assert [f["value"] for f in findings(found, "system", "entry_kind")] == ["conversation"]
    assert [f["value"] for f in findings(found, "system", "client")] == ["openai_agents"]
    models = findings(found, "system", "model")
    assert [m["value"] for m in models] == [support.MODEL]
    assert f"src/repair_desk/agents.py:{model_line()}" in models[0]["cited"]
    assert sorted(f["value"] for f in findings(found, "system", "tool")) == sorted(support.TOOLS)
    proposed = proposal(found)
    assert proposed["entry"]["kind"] == "conversation"
    assert proposed["conversation"]["turn_target"] == "repair_desk.turn:reply"
    assert proposed["model"]["requested"] == support.MODEL


@pytest.mark.lab
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="the setup reader proposes no pythonpath for a src/ layout: "
                          "https://github.com/poisson-labs/poisson-labs/issues/65")
def test_i34_the_reader_proposes_the_src_folder_as_the_entrys_pythonpath(tmp_path: Path) -> None:
    _, found = propose(tmp_path)
    assert proposal(found)["entry"].get("pythonpath") == ["src"]


@pytest.mark.lab
def test_i34_the_reader_finds_the_six_scenarios_each_in_its_own_file(tmp_path: Path) -> None:
    _, found = propose(tmp_path)
    held = findings(found, "scenarios", "scenario")
    assert sorted(f["value"]["id"] for f in held) == sorted(support.SCENARIO_IDS)
    for f in held:
        assert f["cited"] and all(c.startswith(f"scenarios/{f['value']['id']}.toml:") for c in f["cited"]), f["cited"]


@pytest.mark.lab
def test_i34_the_reader_says_the_conversations_can_be_recorded(tmp_path: Path) -> None:
    _, found = propose(tmp_path)
    assert found["recordable"]["value"] is True
    assert found["read"]["whole"] is True


@pytest.mark.lab
def test_i34_nothing_is_missing_but_the_outcome_rules(tmp_path: Path) -> None:
    _, found = propose(tmp_path)
    missing = [(b["block"], m["what"]) for b in found["blocks"] for m in b["not_found"]]
    assert all(what == "outcomes" for _, what in missing), missing
