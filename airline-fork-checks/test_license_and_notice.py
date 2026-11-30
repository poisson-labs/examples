"""The fork keeps OpenAI's licence as it is and says in NOTICE what it is a fork of and what it
changed, so anyone may carry its files under the same terms."""

from __future__ import annotations

from pathlib import Path

import pytest

import github
import support

pytestmark = pytest.mark.files


def test_the_license_is_upstreams_text_byte_for_byte(fork: Path, commit: str) -> None:
    ours = support.blob(fork, commit, "LICENSE")
    theirs = support.blob(fork, support.UPSTREAM_COMMIT, "LICENSE")
    assert theirs is not None and theirs.startswith(b"Copyright 2025 OpenAI"), "upstream's LICENSE is not the one expected"
    assert ours == theirs, "LICENSE is not upstream's text byte for byte"


def test_the_notice_names_upstream_its_address_its_commit_and_its_license(tree: Path) -> None:
    notice = (tree / "NOTICE").read_text(encoding="utf-8")
    for needed in (support.UPSTREAM, f"https://github.com/{support.UPSTREAM}", support.UPSTREAM_COMMIT,
                   "MIT", "Copyright 2025 OpenAI"):
        assert needed in notice, f"NOTICE does not hold {needed!r}"


def test_the_notice_names_what_the_fork_changed(fork: Path, commit: str, tree: Path) -> None:
    """Every file the fork adds or changes is named in NOTICE, by its own name or its folder's."""
    notice = (tree / "NOTICE").read_text(encoding="utf-8")
    changed = support.git(fork, "diff", "--name-only", support.UPSTREAM_COMMIT, commit).split("\n")
    unnamed = []
    for path in filter(None, changed):
        if path in ("NOTICE", "LICENSE"):
            continue
        parts = Path(path).parts
        names = {path, parts[-1], *("/".join(parts[:n]) for n in range(1, len(parts)))} - {"python-backend"}
        if not any(name in notice for name in names):
            unnamed.append(path)
    assert not unnamed, f"NOTICE does not name these changes: {unnamed}"


@pytest.mark.network
@pytest.mark.waits("the fork made on GitHub")
def test_github_serves_the_fork_to_anyone() -> None:
    status, doc = github.read(f"repos/{support.REPO}")
    assert status == 200, f"GitHub answered {status} for {support.REPO} with no credential"
    assert doc["private"] is False and doc["visibility"] == "public"
    assert (doc.get("license") or {}).get("spdx_id") == "MIT"
