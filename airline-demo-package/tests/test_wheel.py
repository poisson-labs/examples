"""The wheel: what `python -P -m build --wheel` makes of the built folder.

The checks build the wheel themselves, twice, from two copies of the folder. AIRLINE_DEMO_WHEEL
names the wheel meant for PyPI; it is held to being that same build.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

import demo_folder as d

pytestmark = pytest.mark.wheel


def inside(wheel: Path) -> dict[str, tuple[int, bytes]]:
    """The wheel's files under the package's folder, by their path inside it."""
    return {name[len(d.PACKAGE) + 1:]: held for name, held in d.wheel_files(wheel).items() if name.startswith(d.PACKAGE + "/")}


# ---------------------------------------------------------------- the same bytes every time

def test_two_builds_of_the_same_folder_give_the_same_wheel_bytes(wheel: Path, second_wheel: Path) -> None:
    """Built again from another copy, in another place, seconds later: the same file name and the
    same bytes."""
    assert wheel.name == second_wheel.name
    if wheel.read_bytes() != second_wheel.read_bytes():
        first, second = d.wheel_files(wheel), d.wheel_files(second_wheel)
        differ = sorted(name for name in {*first, *second} if first.get(name) != second.get(name))
        raise AssertionError(f"two builds differ in {differ[:10] or 'the archive around the same files'}")


def test_no_entry_of_the_wheel_carries_a_time_of_its_own(wheel: Path) -> None:
    with zipfile.ZipFile(wheel) as held:
        times = {info.date_time for info in held.infolist()}
    assert len(times) == 1, f"the wheel's entries carry {len(times)} different times"


# ---------------------------------------------------------------- what the wheel carries

def test_the_wheel_carries_the_built_package_and_no_more(wheel: Path, package: Path) -> None:
    built = {p.relative_to(package).as_posix(): p.read_bytes() for p in sorted(package.rglob("*")) if p.is_file()}
    carried = {name: data for name, (_, data) in inside(wheel).items()}
    assert sorted(carried) == sorted(built), (sorted(set(built) - set(carried))[:10], sorted(set(carried) - set(built))[:10])
    assert carried == built, "a file of the wheel is not the built file's bytes"
    others = sorted(name for name in d.wheel_files(wheel) if not name.startswith(d.PACKAGE + "/") and ".dist-info/" not in name)
    assert not others, f"the wheel carries files outside the package: {others[:10]}"


def test_the_wheels_repo_is_the_forks_commit_byte_for_byte_modes_included(wheel: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    carried = {name[5:]: held for name, held in inside(wheel).items() if name.startswith("repo/")}
    assert sorted(carried) == sorted(at_commit), (sorted(set(at_commit) - set(carried))[:10], sorted(set(carried) - set(at_commit))[:10])
    differ = sorted(name for name in carried if carried[name][1] != at_commit[name][1])
    assert not differ, f"files of the wheel's repo/ that are not the commit's bytes: {differ[:10]}"
    modes = sorted(name for name in carried if carried[name][0] != at_commit[name][0])
    assert not modes, f"files of the wheel's repo/ whose mode is not the commit's: {[(n, oct(carried[n][0]), oct(at_commit[n][0])) for n in modes[:10]]}"


def test_every_tape_the_wheels_manifest_names_is_in_the_wheel_and_matches(wheel: Path) -> None:
    carried = inside(wheel)
    demo = json.loads(carried["demo.json"][1])
    for side in d.SIDES:
        named = {tape["file"]: tape["sha256"] for tape in demo["sides"][side]["tapes"]}
        there = {name.rsplit("/", 1)[1]: d.sha256(data) for name, (_, data) in carried.items()
                 if name.startswith(f"tapes/{side}/") and name.endswith(d.TAPE_SUFFIX)}
        assert named == there, f"{side}: named and missing {sorted(set(named) - set(there))[:5]}, carried and not named {sorted(set(there) - set(named))[:5]}"


def test_the_wheel_declares_no_command_and_nothing_in_it_can_be_executed(wheel: Path) -> None:
    files = d.wheel_files(wheel)
    assert not [name for name in files if name.endswith(".dist-info/entry_points.txt")], "the wheel declares an entry point"
    assert not [name for name in files if ".data/scripts/" in name], "the wheel installs a script"
    assert not [name for name, (mode, _) in files.items() if mode & 0o111], "a file of the wheel can be executed"
    code = sorted(name for name in files if name.endswith((".py", ".pyc", ".so", ".pyd", ".pth")) and not name.startswith(f"{d.PACKAGE}/repo/"))
    assert code == [f"{d.PACKAGE}/__init__.py"], f"the wheel's one module: {code}"


def test_importing_the_installed_wheel_starts_nothing(wheel: Path, tmp_path: Path) -> None:
    site = tmp_path / "site"
    with zipfile.ZipFile(wheel) as held:
        held.extractall(site)
    code = ("import sys, json\nseen = []\n"
            "def hook(event, args):\n"
            "    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'socket.connect', 'socket.getaddrinfo', 'socket.bind'):\n"
            "        seen.append(event)\n"
            "    if event == 'open' and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in 'wax+'):\n"
            "        seen.append('write ' + str(args[0]))\n"
            "sys.addaudithook(hook)\nimport poisson_labs_demo, importlib.resources as r\n"
            "root = r.files('poisson_labs_demo')\n"
            "print(json.dumps({'seen': seen, 'repo': (root / 'repo').is_dir(), 'manifest': (root / 'demo.json').is_file(),\n"
            "                  'tapes': sorted(p.name for p in (root / 'tapes').iterdir())}))\n")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**d.clean_env(), "PYTHONPATH": str(site)}, cwd=str(tmp_path))
    assert done.returncode == 0, done.stderr[-1500:]
    assert json.loads(done.stdout) == {"seen": [], "repo": True, "manifest": True, "tapes": ["base", "change"]}, done.stdout


# ---------------------------------------------------------------- its name, version and requirements

def test_the_wheel_is_the_project_at_the_folders_version(wheel: Path, folder: Path) -> None:
    metadata = d.wheel_metadata(wheel)
    version = d.project(folder)["project"]["version"]
    assert [v for k, v in metadata if k == "Name"] == [d.DISTRIBUTION]
    assert [v for k, v in metadata if k == "Version"] == [version]
    assert wheel.name == f"{d.PACKAGE}-{version}-py3-none-any.whl", wheel.name


def required(wheel: Path) -> dict[str, str]:
    lines = [v for k, v in d.wheel_metadata(wheel) if k == "Requires-Dist"]
    assert not [line for line in lines if ";" in line or "[" in line], f"a requirement with a marker or an extra: {lines}"
    held = d.pinned(lines)
    assert len(held) == len(lines), f"a package is required twice: {lines}"
    return held


def test_the_wheel_requires_the_agents_packages_each_at_the_version_the_fork_pins(wheel: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    """Exactly the three packages the airline agents run on, each `==` one version: the version
    the fork's own list pins at the commit the wheel carries. A replay asks for the same bytes
    the recording did only on the same versions."""
    held = required(wheel)
    assert sorted(held) == sorted(d.RUNTIME_PACKAGES), sorted(held)
    lines = [line for line in at_commit["python-backend/requirements.txt"][1].decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]
    forks = d.pinned(lines)
    assert held == {name: forks[name] for name in d.RUNTIME_PACKAGES}, (held, forks)


@pytest.mark.waits("the recording, and its packages.json copied into the folder as the job wrote it")
def test_the_wheel_requires_the_versions_the_recording_ran_with(wheel: Path, folder: Path) -> None:
    assert not d.stands_in(folder), "the folder's tapes cost nothing: they stand in for the recording"
    ran = {name.lower().replace("_", "-"): version for name, version in d.read_json(folder / "packages.json")["packages"].items()}
    assert required(wheel) == {name: ran[name] for name in d.RUNTIME_PACKAGES}


# ---------------------------------------------------------------- its size

def test_the_wheel_is_within_the_size_budget(wheel: Path, record_property: Any) -> None:
    size = wheel.stat().st_size
    record_property("demo_wheel_bytes", size)
    assert size <= d.WHEEL_BYTE_BUDGET, f"the wheel is {size} bytes; the budget is {d.WHEEL_BYTE_BUDGET}"


def test_the_named_wheel_is_this_folders_build(wheel: Path) -> None:
    """The wheel AIRLINE_DEMO_WHEEL names, the one meant for PyPI, is byte for byte what the folder
    builds."""
    named = d.named_wheel()
    assert named.name == wheel.name
    assert d.sha256(named) == d.sha256(wheel), "the named wheel is not what this folder and this fork's commit build"


@pytest.mark.waits("the recording built into the wheel, and that wheel named by AIRLINE_DEMO_WHEEL")
def test_the_wheel_built_from_the_recording_is_within_the_size_budget(folder: Path, record_property: Any) -> None:
    named = d.named_wheel()
    demo = json.loads(inside(named)["demo.json"][1])
    assert all(float(cost) > 0 for cost in demo["cost_when_recorded_usd"].values()), \
        "the named wheel's tapes cost nothing: they stand in for the recording"
    size = named.stat().st_size
    record_property("demo_wheel_bytes", size)
    assert size <= d.WHEEL_BYTE_BUDGET, f"the wheel is {size} bytes; the budget is {d.WHEEL_BYTE_BUDGET}"
    assert re.fullmatch(r"[0-9a-f]{40}", demo["source"]["commit"])
