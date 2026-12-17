"""I-1: the folder installs on its own with `pip install .`, on Python 3.11 or later, and
`import repair_desk` works from what was installed."""

from __future__ import annotations

import importlib
import sys
import tomllib
from importlib import metadata
from pathlib import Path

import support

DISTRIBUTION = "repair-desk-example"


def test_i01_pyproject_names_the_package_python_and_its_one_dependency() -> None:
    project = tomllib.loads((support.FOLDER / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == DISTRIBUTION
    assert project["requires-python"] == ">=3.11"
    assert project["dependencies"] == ["openai-agents>=0.26,<0.27"]


def test_i01_runs_on_python_3_11_or_later() -> None:
    assert sys.version_info >= (3, 11)


def test_i01_the_installed_distribution_is_this_folder() -> None:
    project = tomllib.loads((support.FOLDER / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    dist = metadata.distribution(DISTRIBUTION)
    assert dist.metadata["Version"] == project["version"]
    required = [r.replace(" ", "") for r in dist.requires or [] if "extra" not in r]
    assert len(required) == 1 and required[0].startswith("openai-agents"), required
    assert sorted(required[0][len("openai-agents"):].split(",")) == ["<0.27", ">=0.26"], required


def test_i01_import_repair_desk_works_and_its_files_are_the_folders() -> None:
    module = importlib.import_module("repair_desk")
    installed = Path(module.__file__).resolve().parent
    if installed == support.PACKAGE.resolve():
        return
    ours = {p.relative_to(support.PACKAGE) for p in support.PACKAGE.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}
    theirs = {p.relative_to(installed) for p in installed.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert ours == theirs, f"installed and folder differ: {sorted(map(str, ours ^ theirs))}"
    for rel in ours:
        assert (installed / rel).read_bytes() == (support.PACKAGE / rel).read_bytes(), f"{rel} differs: reinstall the folder"
