"""GXE.7: a `poisson.toml` we wrote says so in its first comment and names the repo and commit it
was written for (spec 6.1, 11).

A's setup file is the fork's own and lives in the fork, so A's folder holds none. B's is ours: the
OpenTelemetry demo ships none (spec 3.2)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

import gxe
from conftest import Written

pytestmark = pytest.mark.holds("GXE.7")


def _says_we_wrote_it(folder: Path) -> None:
    text = (folder / "poisson.toml").read_text(encoding="utf-8")
    assert text.startswith("#"), f"{folder.name}/poisson.toml does not open with a comment"
    comment = gxe.first_comment(text)
    source = gxe.source_of(folder)
    assert "Written by Poisson Labs" in comment, comment
    assert "not part of that project" in comment, comment
    assert gxe.repo_name(source["repo"]) in comment, f"the first comment does not name {gxe.repo_name(source['repo'])}"
    assert source["commit"] in comment, f"the first comment does not name the pinned commit {source['commit']}"
    assert tomllib.loads(text)["schema"] == "poisson.setup/2"


@pytest.mark.files
def test_the_shop_setup_file_says_we_wrote_it_for_the_pinned_repo_and_commit() -> None:
    """GXE.7: B's poisson.toml opens with a comment saying Poisson Labs wrote it, that it is not part
    of that project, and naming open-telemetry/opentelemetry-demo and the pinned commit."""
    shop = gxe.example_dir(gxe.SHOP)
    assert gxe.source_of(shop)["commit"] == gxe.PINS[gxe.SHOP]["commit"]
    _says_we_wrote_it(shop)


@pytest.mark.files
def test_every_setup_file_in_the_folder_is_one_we_wrote_and_says_so() -> None:
    """GXE.7: any example folder holding a poisson.toml holds one of ours, and it says so; A's
    folder holds none, its setup file being the fork's."""
    for name in gxe.EXAMPLES:
        gxe.example_dir(name)
    assert not (gxe.HERE / gxe.AIRLINE / "poisson.toml").exists()
    held = [p.parent for p in gxe.HERE.glob("*/poisson.toml") if (p.parent / "source.json").is_file()]
    assert gxe.HERE / gxe.SHOP in held
    for folder in held:
        _says_we_wrote_it(folder)


@pytest.mark.synthetic
def test_the_rule_reads_the_first_comment_only(written: Written, tmp_path: Path) -> None:
    """GXE.7: the check bites: a setup file naming another commit, or saying so below its first
    line, is refused."""
    folder = tmp_path / "ours"
    folder.mkdir()
    source_text = (written.box.ge / gxe.SYNTHETIC_OURS / "source.json").read_text(encoding="utf-8")
    (folder / "source.json").write_text(source_text, encoding="utf-8")
    commit = gxe.source_of(folder)["commit"]
    good = gxe.our_setup_text(gxe.SYNTHETIC_REPO, commit)
    (folder / "poisson.toml").write_text(good, encoding="utf-8")
    _says_we_wrote_it(folder)
    for bad in (gxe.our_setup_text(gxe.SYNTHETIC_REPO, "0" * 40), "schema = \"poisson.setup/2\"\n" + good,
                good.replace("Written by Poisson Labs", "Written")):
        (folder / "poisson.toml").write_text(bad, encoding="utf-8")
        with pytest.raises(AssertionError):
            _says_we_wrote_it(folder)
