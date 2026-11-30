"""Checks of the public fork of OpenAI's airline customer-service demo (README.md).

Each check reads a checkout of the fork, named in AIRLINE_FORK, at its source commit. A check
marked `waits` is written against something that does not exist yet; it fails with what it waits
on until that exists, and is never loosened to pass sooner.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import support  # noqa: E402

LANES = (
    ("files", "the fork's files at its source commit, read as data"),
    ("git", "the fork's history, read with git"),
    ("packages", "needs the fork's pinned packages installed"),
    ("harness", "runs the fork through the lab's harness against a scripted provider; needs poisson-labs and poisson-prove"),
    ("network", "one read of GitHub, with no credential"),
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


@pytest.fixture(scope="session")
def fork() -> Path:
    return support.fork_path()


@pytest.fixture(scope="session")
def commit(fork: Path) -> str:
    return support.source_commit(fork)


@pytest.fixture(scope="session")
def tree(fork: Path, commit: str, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The fork's files at its source commit."""
    return support.export(fork, commit, tmp_path_factory.mktemp("fork") / "tree")


@pytest.fixture(scope="session")
def upstream_tree(fork: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Upstream's files at the commit the fork starts from."""
    return support.export(fork, support.UPSTREAM_COMMIT, tmp_path_factory.mktemp("upstream") / "tree")


@pytest.fixture(scope="session")
def setup(tree: Path) -> dict[str, Any]:
    return support.setup_of(tree)
