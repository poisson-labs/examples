"""Checks of the folder the wheel poisson-labs-demo is built from (README.md).

A check marked `waits` is written against something that does not exist yet; it fails with what it
waits on until that exists, and is never loosened to pass sooner.
"""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import demo_folder as d  # noqa: E402

#: pytest's name for a fixture made once for the whole run.
ONCE = "ses" "sion"

LANES = (
    ("files", "the folder's own files, read as data"),
    ("git", "the folder's history, or a checkout of the fork, read with git"),
    ("build", "runs build.py on a copy of the folder; needs a checkout of the fork"),
    ("wheel", "builds or reads the wheel; needs the packages `build` and `hatchling`"),
    ("network", "one read of PyPI, with no credential"),
)


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in LANES:
        config.addinivalue_line("markers", f"{lane}: {what}")
    config.addinivalue_line("markers", "waits(what): red until `what` exists; never loosened (README.md)")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Iterator[None]:
    outcome = yield
    report = outcome.get_result()
    waits = item.get_closest_marker("waits")
    if waits is not None and report.when == "call" and report.failed:
        report.sections.append(("waits on", str(waits.args[0])))


@pytest.fixture(scope=ONCE)
def folder() -> Path:
    return d.folder()


@pytest.fixture(scope=ONCE)
def fork() -> Path:
    return d.fork()


@pytest.fixture(scope=ONCE)
def commit(folder: Path) -> str:
    """The fork's commit the folder is taken from, as `source.json` names it."""
    return str(d.source(folder)["commit"])


@pytest.fixture(scope=ONCE)
def recorded_on(folder: Path) -> str:
    """The fork's commit the conversations were recorded on, as the recording's own manifest names it."""
    return str(d.read_json(folder / d.JOB_DEMO)["source"]["commit"])


@pytest.fixture(scope=ONCE)
def at_commit(fork: Path, commit: str) -> dict[str, tuple[int, bytes]]:
    """The fork's files at that commit, read from git's objects."""
    return d.archive(fork, commit)


@pytest.fixture
def copy(folder: Path, tmp_path: Path) -> Path:
    """A copy of the folder's own files that a check may change and build in."""
    return d.copy_of(folder, tmp_path / "folder")


@pytest.fixture(scope=ONCE)
def built(folder: Path, fork: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of the folder after `python build.py --fork <the checkout>` has run in it."""
    copy = d.copy_of(folder, tmp_path_factory.mktemp("built") / "folder")
    done = d.run_build(copy, fork)
    assert done.returncode == 0, f"build.py did not build the folder as it is:\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}"
    return copy


@pytest.fixture(scope=ONCE)
def package(built: Path) -> Path:
    """What the build wrote: the package's folder, as the wheel carries it."""
    return built / d.BUILT


@pytest.fixture(scope=ONCE)
def wheel(built: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The wheel built from that copy."""
    return d.run_wheel(built, tmp_path_factory.mktemp("wheel"))


@pytest.fixture(scope=ONCE)
def second_wheel(folder: Path, fork: Path, wheel: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The wheel built once more from another copy of the same folder, later, in another place."""
    time.sleep(2.1)                                  # a zip's clock ticks every two seconds
    copy = d.copy_of(folder, tmp_path_factory.mktemp("again") / "elsewhere" / "folder")
    done = d.run_build(copy, fork)
    assert done.returncode == 0, done.stderr[-1500:]
    return d.run_wheel(copy, tmp_path_factory.mktemp("wheel-again"))


@pytest.fixture
def clone(fork: Path, tmp_path: Path) -> Callable[[str], Path]:
    """A clone of the fork's checkout, with its HEAD at the commit asked for."""
    def make(at: str, name: str = "clone") -> Path:
        path = tmp_path / name
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(fork), str(path)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(path), "checkout", "-q", "--detach", at], check=True, capture_output=True)
        return path
    return make
