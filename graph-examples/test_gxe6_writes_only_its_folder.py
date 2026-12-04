"""GXE.6: `regenerate.py` writes nothing outside `graph-examples/<name>/` and its temporary folder,
and leaves no temporary folder behind. The checks list every file before and after (spec 6.3, 11).

Watched: the folder the command is typed from (the whole repository's stand-in), the caller's
HOME, its XDG cache and config folders, and TMPDIR, where the command's temporary folder goes. A
bytecode cache beside the command (`__pycache__`) is Python's, not the command's, and is not
counted."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import gxe
from conftest import Lab, Sandbox, Written

pytestmark = pytest.mark.holds("GXE.6")


def _under(path: str, folder: Path) -> bool:
    return path.startswith(str(folder) + os.sep) or path == str(folder)


@pytest.mark.synthetic
def test_writing_one_example_changes_its_exports_and_manifest_and_nothing_else(lab: Lab) -> None:
    """GXE.6: `regenerate.py synthetic` adds `exports/` and `manifest.json` to its folder; every
    other file and folder watched is as it was, and TMPDIR is empty again."""
    box = lab.sandbox()
    before = gxe.snapshot(*box.watched())
    done = box.run(gxe.SYNTHETIC)
    assert done.returncode == 0, gxe.said(done)
    changed = gxe.changed_paths(before, gxe.snapshot(*box.watched()))
    folder = box.ge / gxe.SYNTHETIC
    allowed = (folder / "exports", folder / "manifest.json")
    assert changed, "the command wrote nothing"
    assert [p for p in changed if not any(_under(p, a) for a in allowed)] == []
    assert list(box.tmpdir.iterdir()) == []


@pytest.mark.synthetic
def test_writing_both_examples_left_every_other_path_alone(wrote: Written) -> None:
    """GXE.6: across the two runs, only the two examples' folders changed."""
    changed = gxe.changed_paths(wrote.before, wrote.after)
    folders = [wrote.box.ge / gxe.SYNTHETIC, wrote.box.ge / gxe.SYNTHETIC_OURS]
    assert [p for p in changed if not any(_under(p, f) for f in folders)] == []


@pytest.mark.synthetic
def test_the_temporary_folder_held_graphs_runs_and_is_gone(wrote: Written) -> None:
    """GXE.6: every Graph ran inside TMPDIR (where the command's temporary folder is made), and
    none of the folders it ran in is left."""
    tmp = Path(os.path.realpath(wrote.box.tmpdir))
    cwds = {call["cwd"] for call in wrote.spy}
    assert cwds
    for cwd in cwds:
        assert _under(os.path.realpath(cwd), tmp), f"Graph ran in {cwd}, outside TMPDIR {tmp}"
        assert not Path(cwd).exists(), f"{cwd} is left behind"
    assert list(wrote.box.tmpdir.iterdir()) == []


@pytest.mark.synthetic
def test_check_writes_nothing(copy: Sandbox) -> None:
    """GXE.6: `--check`, of one example and of all, writes nothing anywhere watched."""
    before = gxe.snapshot(*copy.watched())
    for args in ((gxe.SYNTHETIC, "--check"), ("--all", "--check")):
        done = copy.run(*args)
        assert done.returncode == 0, gxe.said(done)
    assert gxe.changed_paths(before, gxe.snapshot(*copy.watched())) == []


@pytest.mark.synthetic
def test_a_check_that_fails_writes_nothing_and_leaves_no_temporary_folder(copy: Sandbox) -> None:
    """GXE.6: a `--check` that exits 1 cleans up as one that exits 0 does."""
    path = copy.ge / gxe.SYNTHETIC / "exports/part/catalog.json"
    path.write_bytes(path.read_bytes().replace(b'"no_runs": 2', b'"no_runs": 3', 1))
    before = gxe.snapshot(*copy.watched())
    done = copy.run(gxe.SYNTHETIC, "--check")
    assert done.returncode == 1, gxe.said(done)
    assert gxe.changed_paths(before, gxe.snapshot(*copy.watched())) == []


@pytest.mark.synthetic
def test_a_run_that_fails_midway_leaves_no_temporary_folder(lab: Lab) -> None:
    """GXE.6: a change that no longer applies stops the command after its clone and its install;
    it exits non-zero, and its temporary folder is gone."""
    box = lab.sandbox()
    folder = box.ge / gxe.SYNTHETIC
    patch = (folder / "change.patch").read_bytes().replace(b" Be brief.", b" Be very brief.")
    (folder / "change.patch").write_bytes(patch)
    source = gxe.source_of(folder)
    source["change"]["sha256"] = gxe.sha256_hex(patch)
    (folder / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
    before = gxe.snapshot(*box.watched())
    done = box.run(gxe.SYNTHETIC)
    assert done.returncode != 0, gxe.said(done)
    assert list(box.tmpdir.iterdir()) == []
    changed = gxe.changed_paths(before, gxe.snapshot(*box.watched()))
    assert [p for p in changed if not _under(p, folder)] == []


@pytest.mark.network
def test_a_real_run_writes_only_its_folder_and_leaves_no_temporary_folder(tmp_path: Path) -> None:
    """GXE.6: `regenerate.py airline`, installing from PyPI and cloning the fork, as a caller whose
    HOME, caches and TMPDIR are watched: only `graph-examples/airline/` changes (its exports and
    manifest), nothing lands in HOME or a cache (pip's included), and TMPDIR is empty again."""
    gxe.need_regenerate()
    gxe.example_dir(gxe.AIRLINE)
    root = tmp_path / "root"
    ge = gxe.copy_tree(gxe.HERE, root)
    home, tmpdir, xdg = tmp_path / "home", tmp_path / "tmp", tmp_path / "xdg"
    for folder in (home, tmpdir, xdg):
        folder.mkdir()
    watched = (root, home, tmpdir, xdg)
    before = gxe.snapshot(*watched)
    done = gxe.regenerate(root, gxe.AIRLINE, env=gxe.clean_environment(
        HOME=str(home), TMPDIR=str(tmpdir), XDG_CACHE_HOME=str(xdg / "cache"), XDG_CONFIG_HOME=str(xdg / "config")))
    assert done.returncode == 0, gxe.said(done)
    folder = ge / gxe.AIRLINE
    allowed = (folder / "exports", folder / "manifest.json")
    changed = gxe.changed_paths(before, gxe.snapshot(*watched))
    assert [p for p in changed if not any(_under(p, a) for a in allowed)] == []
    assert list(tmpdir.iterdir()) == []
