"""GXE.5: no export, manifest or source file holds an absolute path, a home folder, a user name, a
key, a token or a remote's URL with credentials. The checks scan for the temporary folder's path,
HOME and marker variables planted in the command's environment (spec 6.3 step 3, 11)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import gxe
from conftest import Lab, Written

pytestmark = pytest.mark.holds("GXE.5")


def _scan(files: list[Path], needles: dict[str, str]) -> list[str]:
    hits = []
    for path in files:
        for hit in gxe.private_hits(path.read_text(encoding="utf-8", errors="replace"), needles):
            hits.append(f"{path.name}: {hit}")
    return hits


@pytest.mark.files
def test_no_stored_file_holds_a_path_a_home_a_user_or_a_credential(example: Path) -> None:
    """GXE.5: the stored files, scanned for absolute paths, the home folder and user name of
    whoever runs the checks, and URLs carrying a user or a credential."""
    files = gxe.files_written(example)
    assert any(p.name == "manifest.json" for p in files) and any(p.suffix == ".json" for p in files)
    assert _scan(files, gxe.user_needles()) == []


@pytest.mark.synthetic
def test_nothing_the_command_wrote_holds_its_temporary_folder_the_sandbox_or_a_planted_marker(wrote: Written,
                                                                                              lab: Lab) -> None:
    """GXE.5: what the command wrote, scanned for its temporary folder (TMPDIR), the caller's HOME,
    the sandbox, the mirrors and wheels it was served, the planted KEY, TOKEN and SECRET values, and
    the user name."""
    box = wrote.box
    needles = dict(gxe.user_needles())
    for label, path in (("TMPDIR", box.tmpdir), ("the caller's HOME", box.home), ("the sandbox", box.root),
                        ("the mirrors", lab.mirrors), ("the wheels", lab.wheels)):
        needles[label] = str(path)
        needles[f"{label}, resolved"] = os.path.realpath(path)
    needles.update({f"the planted {name}": value for name, value in gxe.PLANTED.items()})
    files = [p for n in (gxe.SYNTHETIC, gxe.SYNTHETIC_OURS) for p in gxe.files_written(box.ge / n)]
    assert len(files) > 10
    assert _scan(files, needles) == []


@pytest.mark.synthetic
def test_graph_runs_with_home_in_the_temporary_folder_and_no_key_token_or_secret(wrote: Written) -> None:
    """GXE.5: every Graph the command ran had HOME inside its temporary folder and no variable whose
    name holds KEY, TOKEN or SECRET (6.3 step 3), so none could reach an export."""
    tmp = os.path.realpath(wrote.box.tmpdir)
    assert wrote.spy, "the command ran no Graph"
    for call in wrote.spy:
        assert call["secret_names"] == [], f"{call['argv']} ran with {call['secret_names']}"
        home = os.path.realpath(call["home"] or "")
        assert home.startswith(tmp + os.sep), f"{call['argv']} ran with HOME {call['home']}, outside {tmp}"


@pytest.mark.files
def test_the_scan_finds_what_it_looks_for() -> None:
    """GXE.5: the scan itself bites: each kind of thing it looks for is found in a planted text."""
    needles = {"a marker": "gxe-planted-key-7f3a91c2"}
    for text in ('{"cwd": "/private/var/folders/x/T/tmpab12/clone"}', '{"p": "/home/runner/work"}',
                 '{"repo": "https://user:ghp_x@github.com/a/b"}', '{"p": "C:\\\\Users\\\\x"}',
                 '{"env": "gxe-planted-key-7f3a91c2"}', '{"u": "file:///tmp/m"}'):
        assert gxe.private_hits(text, needles), text
    assert gxe.private_hits('{"cited": "airline-support:python-backend/airline/agents.py:102", '
                            '"repo": "https://github.com/poisson-labs/openai-cs-agents-demo"}', needles) == []
