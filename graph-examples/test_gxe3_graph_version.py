"""GXE.3: `regenerate.py` refuses to run when `poisson-graph --version` is not the version in
source.json (spec 6.3 step 1, 11).

The command installs Graph into a fresh virtualenv of its own, so a stub first on the caller's
PATH is never what it runs. The stub is therefore served where the command installs from: a wheel
named poisson-graph at the pinned version whose `--version` prints another (README.md, "Checks",
the yes/no on GXE.3's stub)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import gxe
from conftest import Lab, Written

pytestmark = [pytest.mark.holds("GXE.3"), pytest.mark.synthetic]


@pytest.mark.parametrize("prints", ["poisson-graph {v}+other\n", "poisson-graph 0.2.0\n", "poisson-graph {v}1\n",
                                    "poisson-graph {v} \n", "{v}\n"])
@pytest.mark.parametrize("check", [False, True])
def test_the_command_refuses_a_graph_that_prints_another_version(lab: Lab, written: Written, tmp_path: Path,
                                                                 prints: str, check: bool) -> None:
    """GXE.3: the installed `poisson-graph --version` prints anything but `poisson-graph <version>`:
    the command exits non-zero, saying so, runs no ask and writes nothing."""
    version = gxe.installed_graph_version()
    line = prints.format(v=version)
    log = tmp_path / "stub.log"
    wheels = tmp_path / "stub-wheels"
    gxe.stub_wheel(wheels, version, line, log)
    box = lab.sandbox(exports_from=written.box.ge) if check else lab.sandbox()
    before = gxe.snapshot(*box.watched())
    done = box.run(gxe.SYNTHETIC_OURS, *(["--check"] if check else []),
                   env=box.env(**{gxe.WHEELS_VARIABLE: str(wheels)}))
    assert done.returncode != 0, gxe.said(done)
    assert line.strip() in done.stdout + done.stderr, gxe.said(done)
    assert version in done.stdout + done.stderr, gxe.said(done)
    calls = gxe.spy_lines(log)
    assert calls and all(c["argv"] == ["--version"] for c in calls), f"the stub ran {calls}"
    assert gxe.changed_paths(before, gxe.snapshot(*box.watched())) == []


def test_the_command_installs_the_version_source_json_names(lab: Lab, tmp_path: Path) -> None:
    """GXE.3: source.json names a version the wheels do not hold; the command installs nothing
    else in its place, refuses and writes nothing."""
    box = lab.sandbox()
    folder = box.ge / gxe.SYNTHETIC_OURS
    source = gxe.source_of(folder)
    source["graph"] = "0.0.9"
    (folder / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
    before = gxe.snapshot(*box.watched())
    start = len(gxe.spy_lines(lab.spy_log))
    done = box.run(gxe.SYNTHETIC_OURS)
    assert done.returncode != 0, gxe.said(done)
    assert not [c for c in gxe.spy_lines(lab.spy_log)[start:] if c["argv"][:1] == ["downstream"]]
    assert gxe.changed_paths(before, gxe.snapshot(*box.watched())) == []


def test_the_command_never_runs_a_graph_found_on_the_callers_path(wrote: Written) -> None:
    """GXE.3: the stub first on the caller's PATH, printing another version, was never run."""
    assert not wrote.box.path_log.exists(), wrote.box.path_log.read_text()


def test_the_command_reads_the_installed_graphs_version_before_any_ask(wrote: Written) -> None:
    """GXE.3: each run asks Graph its version, and asks it before any ask."""
    versions = [i for i, c in enumerate(wrote.spy) if c["argv"] == ["--version"]]
    asks = [i for i, c in enumerate(wrote.spy) if c["argv"][:1] == ["downstream"]]
    assert len(versions) >= len(wrote.runs), wrote.spy
    assert versions and asks and versions[0] < asks[0]
