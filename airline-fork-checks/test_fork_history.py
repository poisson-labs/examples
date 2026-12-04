"""The fork's history is OpenAI's, kept as it is, with a short run of the maintainer's own signed
commits on top, and nothing else; and every upstream file the fork has no reason to change is
upstream's byte for byte."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import github
import history
import support

pytestmark = pytest.mark.git


def test_upstreams_commit_is_an_ancestor_of_the_source_commit(fork: Path, commit: str) -> None:
    assert support.git_ok(fork, "merge-base", "--is-ancestor", support.UPSTREAM_COMMIT, commit), \
        "the source commit does not descend from upstream's commit: this is not a fork of its history"
    assert commit != support.UPSTREAM_COMMIT, "the source commit is upstream's own: the fork adds nothing"


def test_every_commit_on_top_descends_from_upstreams_commit(fork: Path, commit: str) -> None:
    """No commit of another history is brought in: each added commit has upstream's commit
    behind it, and the history has upstream's one root."""
    stray = [one for one in support.commits_on_top(fork, commit)
             if not support.git_ok(fork, "merge-base", "--is-ancestor", support.UPSTREAM_COMMIT, one)]
    assert not stray, f"commits that do not descend from upstream's commit: {stray}"
    roots = support.git(fork, "rev-list", "--max-parents=0", commit).split()
    upstream_roots = support.git(fork, "rev-list", "--max-parents=0", support.UPSTREAM_COMMIT).split()
    assert roots == upstream_roots, f"the history has a root that is not upstream's: {sorted(set(roots) - set(upstream_roots))}"


def test_the_history_shares_no_commit_with_an_unrelated_repository(fork: Path, commit: str) -> None:
    """With AIRLINE_FORK_UNRELATED naming a checkout whose history must stay out of the fork: no
    commit of it is in the fork's history."""
    other = os.environ.get("AIRLINE_FORK_UNRELATED")
    if not other:
        pytest.skip("AIRLINE_FORK_UNRELATED names no checkout")
    theirs = set(support.git(Path(other), "rev-list", "--all").split())
    assert theirs, "the unrelated checkout has no commit"
    shared = theirs & set(support.git(fork, "rev-list", commit).split())
    assert not shared, f"{len(shared)} commits of the unrelated repository are in the fork's history"


def test_the_source_commit_is_on_main(fork: Path, commit: str) -> None:
    main = os.environ.get("AIRLINE_FORK_MAIN", "origin/main")
    assert support.git_ok(fork, "rev-parse", "--verify", f"{main}^{{commit}}"), f"the checkout has no {main}"
    assert support.git_ok(fork, "merge-base", "--is-ancestor", commit, main), f"the source commit is not on {main}"


def test_every_commit_on_top_is_the_maintainers_and_signed(fork: Path, commit: str) -> None:
    """Each added commit is authored, committed and signed by the maintainer. A merge GitHub made
    is committed and signed by GitHub, and its files are exactly the merged branch's."""
    added = support.commits_on_top(fork, commit)
    assert added, "the fork adds no commit"
    wrong = {one[:12]: hits for one in added if (hits := history.identity_hits(fork, one))}
    assert not wrong, wrong


@pytest.mark.waits("the fork's pull request merged, and its merge commit written into source.json")
def test_one_source_commit_is_named(fork: Path) -> None:
    named = support.SOURCE["commit"]
    assert isinstance(named, str) and re.fullmatch(r"[0-9a-f]{40}", named), \
        "source.json names no source commit yet: it is the merge commit of the fork's pull request, all 40 characters"
    assert support.git_ok(fork, "cat-file", "-e", f"{named}^{{commit}}"), "the checkout does not hold the named commit"
    assert os.environ.get("AIRLINE_FORK_COMMIT") in (None, "", named), "AIRLINE_FORK_COMMIT names another commit"


@pytest.mark.network
@pytest.mark.waits("the fork made on GitHub")
def test_github_reports_a_fork_of_openais_repository() -> None:
    status, doc = github.read(f"repos/{support.REPO}")
    assert status == 200, f"GitHub answered {status} for {support.REPO}"
    assert doc["fork"] is True, "GitHub does not report the repository as a fork"
    assert doc["parent"]["full_name"] == support.UPSTREAM and doc["source"]["full_name"] == support.UPSTREAM


@pytest.mark.network
@pytest.mark.waits("the fork's source commit on GitHub")
def test_github_shows_every_commit_on_top_as_verified(fork: Path, commit: str) -> None:
    for one in support.commits_on_top(fork, commit):
        status, doc = github.read(f"repos/{support.REPO}/commits/{one}")
        assert status == 200, f"GitHub answered {status} for commit {one[:12]}"
        assert doc["commit"]["verification"]["verified"] is True, f"GitHub shows {one[:12]} as unverified"


# ---- what the fork leaves as upstream made it


def test_only_the_files_the_fork_has_reason_to_change_differ_from_upstream(fork: Path, commit: str) -> None:
    """Upstream's files are changed in four places and nowhere else; none is removed, renamed or
    given another mode."""
    lines = support.git(fork, "diff", "--raw", "--no-renames", support.UPSTREAM_COMMIT, commit).splitlines()
    touched, wrong = [], []
    for line in lines:
        meta, path = line.split("\t", 1)
        old_mode, new_mode, _, _, status = meta.lstrip(":").split()
        if status == "A":
            continue
        touched.append(path)
        if status != "M" or path not in support.MAY_CHANGE:
            wrong.append(f"{status} {path}")
        elif old_mode != new_mode:
            wrong.append(f"mode {path}")
    assert not wrong, f"upstream files changed that the fork has no reason to change: {wrong}"


def test_the_front_end_and_the_screenshot_are_upstreams(fork: Path, commit: str) -> None:
    for path in ("ui", "screenshot.jpg"):
        ours = support.git(fork, "rev-parse", f"{commit}:{path}").strip()
        theirs = support.git(fork, "rev-parse", f"{support.UPSTREAM_COMMIT}:{path}").strip()
        assert ours == theirs, f"{path} is not upstream's byte for byte"


def test_the_readme_keeps_upstreams_text_whole_below_the_forks_part(fork: Path, commit: str) -> None:
    ours = support.blob(fork, commit, "README.md") or b""
    theirs = support.blob(fork, support.UPSTREAM_COMMIT, "README.md") or b""
    assert ours.endswith(theirs) and len(ours) > len(theirs), "README.md does not end with upstream's README, whole"
    top = ours[: len(ours) - len(theirs)].decode("utf-8")
    assert f"https://github.com/{support.UPSTREAM}" in top, "the fork's part of the README does not link upstream"
    assert "fork" in top.lower(), "the fork's part of the README does not say it is a fork"


def test_gitignore_keeps_upstreams_lines_and_ignores_devlog(fork: Path, commit: str) -> None:
    ours = (support.blob(fork, commit, ".gitignore") or b"").decode("utf-8").splitlines()
    theirs = (support.blob(fork, support.UPSTREAM_COMMIT, ".gitignore") or b"").decode("utf-8").splitlines()
    assert ours[: len(theirs)] == theirs, ".gitignore does not start with upstream's lines"
    assert "devlog.md" in ours[len(theirs):], ".gitignore does not ignore devlog.md"


RENDER = r"""
import json, sys
sys.path.insert(0, sys.argv[1] + "/python-backend")
from types import SimpleNamespace
from airline import agents
from airline.context import AirlineAgentContext
out = {}
states = [AirlineAgentContext(), AirlineAgentContext(confirmation_number="LL0EZ6", flight_number="FLT-123", seat_number="23A",
                                                    compensation_case_id="CMP-1")]
for name in ("triage_agent", "seat_special_services_agent", "flight_information_agent", "booking_cancellation_agent",
             "refunds_compensation_agent", "faq_agent"):
    agent = getattr(agents, name)
    said = agent.instructions
    out[name] = [said(SimpleNamespace(context=SimpleNamespace(state=state)), agent) if callable(said) else said for state in states]
    out[name + ".model"] = agent.model
print(json.dumps(out))
"""


def rendered(tree: Path, model: str | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "OPENAI_DEFAULT_MODEL"}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "OPENAI_API_KEY": "not-a-key-and-never-sent"})
    if model is not None:
        env["OPENAI_DEFAULT_MODEL"] = model
    ran = subprocess.run([sys.executable, "-c", RENDER, str(tree)], capture_output=True, text=True, env=env, cwd=str(tree))
    assert ran.returncode == 0, ran.stderr[-3000:]
    import json

    return json.loads(ran.stdout.splitlines()[-1])


@pytest.mark.packages
def test_each_agents_instructions_are_upstreams_text_with_one_policy_line_for_the_refunds_agent(
        tree: Path, upstream_tree: Path) -> None:
    """Five agents are told upstream's text to the character. The refunds agent is told upstream's
    text with one line added before step 1, the refunds policy, and no other character changed.
    Both with an empty trip and with a trip filled in."""
    ours, theirs = rendered(tree), rendered(upstream_tree)
    for name in theirs:
        if name.endswith(".model"):
            continue
        if name == "refunds_compensation_agent":
            assert ours[name] == [with_the_policy_line(said) for said in theirs[name]], \
                f"{name}'s instructions are not upstream's with the one policy line before step 1"
        else:
            assert ours[name] == theirs[name], f"{name}'s instructions differ from upstream's"


def with_the_policy_line(said: str) -> str:
    lines = said.splitlines(keepends=True)
    first = next(n for n, line in enumerate(lines) if line.lstrip().startswith("1. "))
    return "".join([*lines[:first], support.POLICY_LINE + "\n", *lines[first:]])


@pytest.mark.packages
def test_the_agents_run_on_the_model_the_run_names_and_on_upstreams_without_one(tree: Path) -> None:
    named, unnamed = rendered(tree, model="a-model-the-run-names"), rendered(tree)
    for name, value in named.items():
        if name.endswith(".model"):
            assert value == "a-model-the-run-names", f"{name} is {value!r} when the run names a model"
            assert unnamed[name] == support.UPSTREAMS_MODEL, f"{name} is {unnamed[name]!r} when no model is named"
