"""GXE.4: the pull-request export's head id is the same on two runs in two fresh clones (spec 6.3
step 4, 11).

The command commits the change with the author and committer both `Poisson Labs Examples
<examples@poissonlabs.ai>`, both dates 2026-12-04T00:00:00Z, the message `Refunds agent pays on
any complaint`, and no signature, so nothing of the machine or the person running it reaches the
head's id. The checks run it twice under two different callers' git settings and compare."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import gxe
from conftest import Lab, Sandbox, Written

pytestmark = pytest.mark.holds("GXE.4")


def _another_caller(box: Sandbox, tmp_path: Path) -> dict[str, str]:
    """A caller whose git would sign every commit with a key that does not exist, under another
    name, at another time, in another time zone."""
    config = tmp_path / "caller.gitconfig"
    config.write_text("[user]\n\tname = Someone Else\n\temail = someone@example.invalid\n\tsigningkey = /nonexistent/key\n"
                      "[commit]\n\tgpgsign = true\n[gpg]\n\tformat = ssh\n", encoding="utf-8")
    return box.env(GIT_CONFIG_GLOBAL=str(config), GIT_AUTHOR_NAME="Someone Else", GIT_AUTHOR_EMAIL="someone@example.invalid",
                   GIT_AUTHOR_DATE="2031-05-06T07:08:09+05:00", GIT_COMMITTER_NAME="Someone Else",
                   GIT_COMMITTER_EMAIL="someone@example.invalid", GIT_COMMITTER_DATE="2031-05-06T07:08:09+05:00",
                   EMAIL="someone@example.invalid", TZ="Pacific/Kiritimati")


def _head(folder: Path) -> str:
    return json.loads((folder / gxe.PART_EXPORTS["pull-request"]).read_bytes())["asked"]["head"]


@pytest.mark.synthetic
def test_two_runs_in_two_fresh_clones_under_two_callers_give_one_head(lab: Lab, tmp_path: Path) -> None:
    """GXE.4: run twice, in two sandboxes, as two different callers; the pull-request exports are
    the same bytes, and the head is the commit 6.3 step 4 describes."""
    first, second = lab.sandbox(), lab.sandbox()
    one = first.run(gxe.SYNTHETIC)
    two = second.run(gxe.SYNTHETIC, env=_another_caller(second, tmp_path))
    assert one.returncode == 0, gxe.said(one)
    assert two.returncode == 0, gxe.said(two)
    a, b = first.ge / gxe.SYNTHETIC, second.ge / gxe.SYNTHETIC
    assert (a / gxe.PART_EXPORTS["pull-request"]).read_bytes() == (b / gxe.PART_EXPORTS["pull-request"]).read_bytes()
    patch = (a / "change.patch").read_bytes()
    assert _head(a) in gxe.heads_expected(str(lab.mirrors / gxe.SYNTHETIC), lab.synthetic.commit, patch, tmp_path / "heads")


@pytest.mark.synthetic
def test_the_pull_request_is_asked_from_the_pinned_commit_though_main_has_moved(wrote: Written, lab: Lab) -> None:
    """GXE.4: the remote's main has moved past the pin. The pull-request export still reads its
    base and merge base as the pinned commit, its base found by default and its declaration from
    the head (spec 3.1 step 7), and the working-tree export compares from the pinned commit (3.1
    step 6). Otherwise the stored export would change whenever the remote's main moves (README.md,
    "Checks", the yes/no on the base)."""
    assert lab.synthetic.tip != lab.synthetic.commit
    folder = wrote.box.ge / gxe.SYNTHETIC
    asked = json.loads((folder / gxe.PART_EXPORTS["pull-request"]).read_bytes())["asked"]
    assert asked["ask"] == "pull_request"
    assert asked["base"] == lab.synthetic.commit, f"the base is {asked['base']}, main's tip is {lab.synthetic.tip}"
    assert asked["merge_bases"] == [lab.synthetic.commit]
    assert asked["base_from"] == "default" and asked["declaration_from"] == "head"
    tree = json.loads((folder / gxe.PART_EXPORTS["working-tree"]).read_bytes())["asked"]
    assert [r["compared_from"] for r in tree["repos"]] == [lab.synthetic.commit]


@pytest.mark.network
def test_two_real_runs_in_two_fresh_clones_give_the_stored_pull_request_export(tmp_path: Path) -> None:
    """GXE.4: `regenerate.py airline` run twice, in two fresh clones of the fork, as two callers:
    both write the stored pull-request export, byte for byte, and its head is the commit 6.3 step 4
    describes."""
    gxe.need_regenerate()
    airline = gxe.example_dir(gxe.AIRLINE)
    stored = (airline / gxe.PART_EXPORTS["pull-request"]).read_bytes()
    heads = []
    for run in (1, 2):
        root = tmp_path / f"run-{run}" / "root"
        ge = gxe.copy_tree(gxe.HERE, root)
        env = gxe.clean_environment(TMPDIR=str(tmp_path))
        if run == 2:
            config = tmp_path / "caller.gitconfig"
            config.write_text("[user]\n\tname = Someone Else\n\temail = someone@example.invalid\n"
                              "\tsigningkey = /nonexistent/key\n[commit]\n\tgpgsign = true\n[gpg]\n\tformat = ssh\n",
                              encoding="utf-8")
            env.update(GIT_CONFIG_GLOBAL=str(config), GIT_AUTHOR_NAME="Someone Else", GIT_COMMITTER_NAME="Someone Else",
                       GIT_AUTHOR_DATE="2031-05-06T07:08:09+05:00", GIT_COMMITTER_DATE="2031-05-06T07:08:09+05:00",
                       TZ="Pacific/Kiritimati")
        done = gxe.regenerate(root, gxe.AIRLINE, env=env)
        assert done.returncode == 0, gxe.said(done)
        written = (ge / gxe.AIRLINE / gxe.PART_EXPORTS["pull-request"]).read_bytes()
        assert written == stored, f"run {run} wrote another pull-request export"
        heads.append(_head(ge / gxe.AIRLINE))
        shutil.rmtree(root.parent)
    source = gxe.source_of(airline)
    patch = (airline / "change.patch").read_bytes()
    assert heads[0] == heads[1]
    assert heads[0] in gxe.heads_expected(source["repo"], source["commit"], patch, tmp_path / "heads")
