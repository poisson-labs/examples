"""I-35: `poisson doctor --dir` on the folder, with `OPENAI_API_KEY` set to placeholder text
and the network off, says the folder is ready, finds its setup file and names its system, and
names no tool or package missing."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

import support

pytestmark = pytest.mark.lab
COPIED = shutil.ignore_patterns(".git", ".venv", "venv", ".poisson", "__pycache__", ".pytest_cache", "*.egg-info", "build", "dist")


def test_i35_doctor_says_the_folder_is_ready(tmp_path: Path, monkeypatch: Any, capsys: Any) -> None:
    from poisson_labs import cli

    folder = tmp_path / "repair-desk"
    shutil.copytree(support.FOLDER, folder, ignore=COPIED)
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")
    code = cli.main(["doctor", "--json", "--dir", str(folder)])
    said = json.loads(capsys.readouterr().out)
    assert code == 0, said
    assert said["ready"] is True
    assert said["poisson_toml"] == "found"
    assert said["system"] == "repair-desk"
    assert all(tool.get("version") for tool in said.get("tools", {}).values()), said.get("tools")
