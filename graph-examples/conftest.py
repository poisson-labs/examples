"""Checks of the graph-examples folder: the stored Graph exports and the command that regenerates
them (README.md, "Checks"; "Site — Spec Graph Examples", sections 6 and 11, GXE.1 to GXE.7).

Each check names the invariant it holds. They are marked by what they need, as the airline fork's
checks are: `files` reads the stored examples as data; `synthetic` runs the command on a made-up
system with no network; `network` runs it, and Graph, on the real pinned repositories.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gxe  # noqa: E402

LANES = (
    ("files", "the stored examples, read as data"),
    ("synthetic", "runs regenerate.py on a made-up system served from a local mirror and a local wheel; no network; "
                  "needs poisson-graph installed where pytest runs"),
    ("network", "installs poisson-graph from PyPI and clones the pinned repositories"),
)


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in LANES:
        config.addinivalue_line("markers", f"{lane}: {what}")
    config.addinivalue_line("markers", "holds(invariant): the invariant of spec section 11 the check holds")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Iterator[None]:
    outcome = yield
    report = outcome.get_result()
    holds = item.get_closest_marker("holds")
    if holds is not None and report.when == "call" and report.failed:
        report.sections.append(("holds", str(holds.args[0])))


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_call(item: pytest.Item) -> None:
    """A check that runs the command fails, in its own call and never in a fixture, when the
    command is not there yet: so on a tree without it each such check is one failure that says so."""
    if item.get_closest_marker("synthetic") or item.get_closest_marker("network"):
        gxe.need_regenerate()


# ----------------------------------------------------------------------------------------------
# The stored examples


@pytest.fixture(scope="session", params=gxe.EXAMPLES)
def example(request: pytest.FixtureRequest) -> Path:
    """An example's folder. Whether it is there is checked by the check that reads it."""
    return gxe.HERE / request.param


# ----------------------------------------------------------------------------------------------
# The synthetic lane


@dataclass
class Sandbox:
    """A folder the command is typed from, with its own HOME, TMPDIR and caches, and a stub
    `poisson-graph` first on PATH that is not Graph and must never be run."""

    root: Path
    lab: "Lab"
    home: Path = field(init=False)
    tmpdir: Path = field(init=False)
    xdg: Path = field(init=False)
    path_log: Path = field(init=False)
    stubs: Path = field(init=False)

    def __post_init__(self) -> None:
        self.home = self.root.parent / "home"
        self.tmpdir = self.root.parent / "tmp"
        self.xdg = self.root.parent / "xdg"
        self.path_log = self.root.parent / "path-stub.log"
        for folder in (self.home, self.tmpdir, self.xdg):
            folder.mkdir(parents=True, exist_ok=True)
        self.stubs = gxe.path_stub(self.root.parent / "stubs", "poisson-graph 9.9.9\n", self.path_log)

    @property
    def ge(self) -> Path:
        return self.root / "graph-examples"

    def env(self, **extra: str) -> dict[str, str]:
        env = gxe.clean_environment(
            HOME=str(self.home), TMPDIR=str(self.tmpdir), XDG_CACHE_HOME=str(self.xdg / "cache"),
            XDG_CONFIG_HOME=str(self.xdg / "config"), PIP_DISABLE_PIP_VERSION_CHECK="1",
            PATH=f"{self.stubs}{os.pathsep}{os.environ.get('PATH', '')}",
            **{gxe.WHEELS_VARIABLE: str(self.lab.wheels), gxe.MIRRORS_VARIABLE: str(self.lab.mirrors)},
            **gxe.PLANTED)
        env.update(extra)
        return env

    def run(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return gxe.regenerate(self.root, *args, env=env or self.env())

    def watched(self) -> tuple[Path, ...]:
        """Everything the command could write to but its example's folder and its temporary folder."""
        return (self.root, self.home, self.tmpdir, self.xdg)


@dataclass
class Lab:
    base: Path
    wheels: Path
    spy_log: Path
    mirrors: Path
    synthetic: gxe.Mirror
    ours: gxe.Mirror
    count: int = 0

    def sandbox(self, *, exports_from: Path | None = None) -> Sandbox:
        """A fresh sandbox holding the command and both synthetic examples. With `exports_from`, the
        examples are copied from that sandbox's graph-examples, exports and manifest included."""
        self.count += 1
        root = self.base / f"sandbox-{self.count}" / "root"
        root.mkdir(parents=True)
        box = Sandbox(root, self)
        ge = gxe.copy_command_files(gxe.HERE, root)
        if exports_from is not None:
            for name in (gxe.SYNTHETIC, gxe.SYNTHETIC_OURS):
                shutil.copytree(exports_from / name, ge / name)
        else:
            gxe.write_synthetic_example(ge, gxe.SYNTHETIC, self.synthetic, ours=False)
            gxe.write_synthetic_example(ge, gxe.SYNTHETIC_OURS, self.ours, ours=True)
        return box


@pytest.fixture(scope="session")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Lab:
    """The installed Graph as a local wheel, and a local mirror for each synthetic example."""
    base = tmp_path_factory.mktemp("gxe")
    spy_log = base / "graph-spy.log"
    wheels = base / "wheels"
    gxe.spy_wheel(wheels, spy_log)
    mirrors = base / "mirrors"
    mirrors.mkdir()
    synthetic = gxe.make_mirror(mirrors, gxe.SYNTHETIC, with_setup=True)
    ours = gxe.make_mirror(mirrors, gxe.SYNTHETIC_OURS, with_setup=False)
    return Lab(base, wheels, spy_log, mirrors, synthetic, ours)


@dataclass
class Written:
    """One sandbox in which the command wrote both synthetic examples, watched as it did."""

    box: Sandbox
    runs: list[subprocess.CompletedProcess[str]]
    before: dict[str, str]
    after: dict[str, str]
    spy: list[dict[str, Any]]


@pytest.fixture(scope="session")
def written(lab: Lab) -> Written:
    box = lab.sandbox()
    if not gxe.REGENERATE.is_file():
        return Written(box, [], {}, {}, [])
    before = gxe.snapshot(*box.watched())
    start = len(gxe.spy_lines(lab.spy_log))
    runs = [box.run(gxe.SYNTHETIC), box.run(gxe.SYNTHETIC_OURS)]
    after = gxe.snapshot(*box.watched())
    spy = gxe.spy_lines(lab.spy_log)[start:]
    return Written(box, runs, before, after, spy)


@pytest.fixture
def wrote(written: Written) -> Written:
    """The written sandbox, after checking that both runs exited 0."""
    for done in written.runs:
        assert done.returncode == 0, gxe.said(done)
    return written


@pytest.fixture
def copy(lab: Lab, wrote: Written) -> Sandbox:
    """A fresh sandbox holding what the command wrote, for a check to plant a mistake in."""
    return lab.sandbox(exports_from=wrote.box.ge)
