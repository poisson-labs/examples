"""With the setup file taken away, the lab's mechanical read of the fork still finds how the
agents are called, the scenarios and the outcomes, each from a line of the fork it cites."""

from __future__ import annotations

import shutil
import tomllib
from pathlib import Path
from typing import Any

import pytest

import support

pytestmark = pytest.mark.harness


def proposal(tree: Path, work: Path) -> tuple[Path, dict[str, Any]]:
    from poisson_labs import setup as reader

    repo = work / support.SYSTEM
    shutil.copytree(tree, repo)
    (repo / "poisson.toml").unlink()
    return repo, reader.propose(str(repo))


def block(found: dict[str, Any], name: str) -> dict[str, Any]:
    return next(b for b in found["blocks"] if b["block"] == name)


def cited(repo: Path, cite: str) -> bool:
    path, _, line = cite.rpartition(":")
    file = repo / path
    return bool(path) and ".." not in Path(path).parts and file.is_file() and \
        1 <= int(line) <= len(file.read_text(encoding="utf-8", errors="replace").splitlines())


def test_the_read_finds_the_scenario_files_in_the_setups_order(tree: Path, tmp_path: Path, setup: dict[str, Any]) -> None:
    repo, found = proposal(tree, tmp_path)
    scenarios = block(found, "scenarios")
    assert "scenarios" not in {missing["what"] for missing in scenarios["not_found"]}, scenarios["not_found"]
    got = [(f["value"]["id"], f["value"]["input"]) for f in scenarios["findings"]]
    assert got == [(card["id"], card["input"]) for card in setup["scenarios"]]
    assert all(cited(repo, c) and c.startswith("scenarios/") for f in scenarios["findings"] for c in f["cited"])


def test_the_read_says_the_agents_can_be_recorded(tree: Path, tmp_path: Path) -> None:
    repo, found = proposal(tree, tmp_path)
    assert found["recordable"]["value"] is True, found["recordable"]
    assert all(cited(repo, c) for c in found["recordable"]["cited"])
    assert found["read"]["whole"] is True


@pytest.mark.waits("a release of poisson-labs whose mechanical read does not take a guardrail's own run for the conversation's "
                   "entry, follows imports under the entry's pythonpath, and finds the outcomes of a conversation entry")
def test_the_read_finds_how_the_agents_are_called_the_scenarios_and_the_outcomes(tree: Path, tmp_path: Path, setup: dict[str, Any]) -> None:
    repo, found = proposal(tree, tmp_path)
    for name in ("system", "scenarios", "outcomes"):
        one = block(found, name)
        assert one["findings"], f"{name}: nothing found"
        assert all(cited(repo, c) for f in one["findings"] for c in f["cited"]), name
    system = block(found, "system")
    assert not {"entry", "model"} & {missing["what"] for missing in system["not_found"]}, system["not_found"]
    entries = [f for f in system["findings"] if f["what"] == "entry"]
    assert len(entries) == 1 and entries[0]["value"].endswith(":reply"), [f["value"] for f in entries]
    assert any(f["what"] == "client" and f["value"] == "openai_agents" for f in system["findings"])
    text = "\n".join(line.split("# confirm")[0].rstrip() for line in found["text"].splitlines())
    proposed = tomllib.loads(text)
    assert proposed["entry"].get("target") == setup["entry"].get("target")
    assert proposed["model"].get("requested") == setup["model"]["requested"]
    assert proposed["axes"]["scenario"]["values"] == [card["id"] for card in setup["scenarios"]]
