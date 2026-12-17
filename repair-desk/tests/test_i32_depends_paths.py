"""I-32: every `paths` entry of every `[depends]` table names a file of the folder, and every
file under `src/repair_desk/` but the two `__init__.py` files is in exactly one table's
`paths`. The agent's table names its repo, `repair-desk`; every table cites a line of one of its
own files, as `repair-desk:<path>:<line>`; and Graph's setup check accepts the file (skipped
when poisson-graph is not installed)."""

from __future__ import annotations

import importlib.util
import re
import tomllib
from collections import Counter
from typing import Any

import pytest

import support

PARTS = {"repair-desk": ("agent", None), "scheduling": ("service", ["find_slots", "book_visit", "get_booking", "cancel_or_move"]),
         "payments": ("service", ["take_deposit", "cancel_or_move"]), "notifications": ("service", ["send_confirmation"])}


def depends() -> dict[str, Any]:
    return tomllib.loads((support.FOLDER / "poisson.toml").read_text(encoding="utf-8"))["depends"]


def test_i32_the_four_parts_with_their_kinds_and_tools() -> None:
    held = depends()
    assert sorted(held) == sorted(PARTS)
    for name, (kind, tools) in PARTS.items():
        assert held[name]["kind"] == kind and held[name]["version_from"] == "git", name
        if tools is not None:
            assert held[name]["tools"] == tools, name


def test_i32_every_path_names_a_file_of_the_folder() -> None:
    for name, table in depends().items():
        for path in table.get("paths", []):
            target = (support.FOLDER / path).resolve()
            assert target.is_file() and support.FOLDER.resolve() in target.parents, f"{name}: {path}"


def test_i32_every_package_file_is_in_exactly_one_part() -> None:
    counted = Counter(p for table in depends().values() for p in table.get("paths", []))
    files = sorted(p.relative_to(support.FOLDER).as_posix() for p in support.PACKAGE.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts and p.name != "__init__.py" and p.suffix != ".pyc")
    assert {f: counted[f] for f in files if counted[f] != 1} == {}
    inits = sorted(p.relative_to(support.FOLDER).as_posix() for p in support.PACKAGE.rglob("__init__.py"))
    assert inits == ["src/repair_desk/__init__.py", "src/repair_desk/services/__init__.py"]


def test_i32_the_agent_names_its_repo_and_every_part_cites_a_line_of_its_own_files() -> None:
    held = depends()
    assert held["repair-desk"].get("repo") == "repair-desk"
    for name, table in held.items():
        cited = table.get("cited")
        assert isinstance(cited, list) and cited, f"{name}: no cited line"
        for citation in cited:
            found = re.fullmatch(r"repair-desk:(.+):([1-9]\d*)", str(citation))
            assert found is not None, f"{name}: {citation!r} is not repair-desk:<path>:<line>"
            path, line = found.group(1), int(found.group(2))
            assert path in table.get("paths", []), f"{name}: {citation!r} cites a file not in its paths"
            lines = (support.FOLDER / path).read_text(encoding="utf-8").splitlines()
            assert line <= len(lines) and lines[line - 1].strip(), f"{name}: {citation!r} cites no line of the file"


@pytest.mark.skipif(importlib.util.find_spec("poisson_graph") is None,
                    reason="poisson-graph is not installed, so Graph's setup check cannot run")
def test_i32_graphs_setup_check_accepts_the_file() -> None:
    from poisson_graph.map import check_setup

    problems = check_setup((support.FOLDER / "poisson.toml").read_text(encoding="utf-8"))
    assert problems == (), problems
