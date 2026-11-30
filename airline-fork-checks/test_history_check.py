"""Nothing the fork adds holds a key, somebody's machine, or text a public repository does not
carry; and that was checked, with its report kept, before any of it was pushed."""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
from typing import Any

import pytest

import github
import history
import support

pytestmark = pytest.mark.git

# Text shaped like each thing the check looks for, put together here so that no line of this
# file is itself shaped like one.
SHAPED = {
    "an OpenAI key": "sk-" + "proj-" + "A1b2C3d4" * 5,
    "an Anthropic key": "sk-" + "ant-" + "api03-" + "A1b2C3d4" * 5,
    "an AWS key id": "AKIA" + "IOSFODNN7EXAMPLE",
    "a Google key": "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q",
    "a Groq key": "gsk_" + "A1b2C3d4" * 4,
    "an xAI key": "xai-" + "A1b2C3d4" * 4,
    "a private-key block": "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
    "a password or key given a value": 'pass' + 'word = "' + 'hunter2hunter2"',
    "an absolute path": "/Us" + "ers/someone/code/fork/poisson.toml",
    "a section sign": "see " + chr(0xA7) + "3.2",
    "a line crediting a writing tool": "Co-Authored" + "-By: A Writing Tool <tool@example.test>",
}
PLAIN = (
    "Move each agent's instructions into a file of its own",
    'env = "OPENAI_API_KEY"',
    "client = AsyncOpenAI(api_key=os.environ[name])",
    'simuser_model = "claude-sonnet-5-5"',
    "https://github.com/openai/openai-cs-agents-demo",
    "the flight left on time and the seat was changed",
)


@pytest.mark.parametrize("what", sorted(SHAPED))
def test_the_check_catches(what: str) -> None:
    assert what in history.text_hits(f"    value: {SHAPED[what]} and more"), what


@pytest.mark.parametrize("line", PLAIN)
def test_the_check_passes_plain_text(line: str) -> None:
    assert history.text_hits(line) == []


def test_the_check_catches_a_withheld_word_and_only_as_a_word() -> None:
    """The withheld words are kept as digests. One made-up word is among them for this check."""
    assert len(history.WITHHELD) >= 20
    assert history.withheld_in("sent by Samplewithheld today") == ["Samplewithheld"]
    assert history.withheld_in("a/samplewithheld/path.py") == ["samplewithheld"]
    assert history.withheld_in("the samplewithhelder and an unsamplewithheld") == []


def test_no_commit_on_top_holds_a_key_a_machine_or_withheld_text(fork: Path, commit: str) -> None:
    report = history.check(fork, commit)
    assert report["commits"], "the fork adds no commit"
    assert report["passed"], "\n".join(f"{h['commit'][:12]} {h['where']}: {h['what']}" for h in report["hits"])


def reports() -> list[dict[str, Any]]:
    given = os.environ.get("AIRLINE_FORK_HISTORY_REPORT")
    assert given, ("the history check's report is kept before the first push: run history.py and name its report, "
                   "or a folder of reports, in AIRLINE_FORK_HISTORY_REPORT")
    path = Path(given).expanduser()
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    assert files, f"no report at {path}"
    return [json.loads(file.read_text(encoding="utf-8")) for file in files]


def when(text: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def test_a_kept_report_covers_every_commit_on_top_and_passed(fork: Path, commit: str) -> None:
    held = reports()
    for report in held:
        assert report["format"] == "fork-history-check/1" and report["upstream_commit"] == support.UPSTREAM_COMMIT
        assert report["passed"] is True and report["hits"] == [], f"a kept report did not pass: {report['tip'][:12]}"
        assert report["range"] == f"{support.UPSTREAM_COMMIT}..{report['tip']}"
        when(report["checked_at"])
    covered = {one for report in held for one in report["commits"]}
    missing = [one[:12] for one in support.commits_on_top(fork, commit) if one not in covered]
    # A merge GitHub made exists only after its branch was pushed; its branch's commits are the ones checked before.
    missing = [one for one in missing if not _merged_on_github(fork, one)]
    assert not missing, f"commits no kept report covers: {missing}"


def _merged_on_github(fork: Path, short: str) -> bool:
    full = support.git(fork, "rev-parse", short).strip()
    parents = support.git(fork, "show", "-s", "--format=%P", full).split()
    committer = tuple(support.git(fork, "show", "-s", "--format=%cn\t%ce", full).strip().split("\t"))
    return len(parents) == 2 and committer == support.GITHUB and not history.identity_hits(fork, full)


def pushed_unchecked(pushes: list[dict[str, Any]], held: list[dict[str, Any]], upstream: set[str], merges: set[str]) -> list[str]:
    """The pushes that put a commit on GitHub with no passed report of it made earlier. `pushes`
    is GitHub's list of a repository's activity: each has `after` (the commit a ref was moved
    to), `timestamp` and `ref`."""
    wrong = []
    for push in pushes:
        after = push.get("after")
        if not after or set(after) == {"0"} or after in upstream or after in merges:
            continue
        at = when(push["timestamp"])
        if not any(report["passed"] and after in report["commits"] and when(report["checked_at"]) < at for report in held):
            wrong.append(f"{push.get('ref')} moved to {after[:12]} at {push['timestamp']}")
    return wrong


def _upstream_and_merges(fork: Path, commit: str) -> tuple[set[str], set[str]]:
    upstream = set(support.git(fork, "rev-list", support.UPSTREAM_COMMIT).split())
    merges = {one for one in support.commits_on_top(fork, commit) if _merged_on_github(fork, one[:40])}
    return upstream, merges


def test_no_listed_push_came_before_its_history_check(fork: Path, commit: str) -> None:
    """On a list of pushes in GitHub's shape, named in AIRLINE_FORK_PUSHES: every push of a
    commit that is not upstream's came after a passed report that covers it."""
    given = os.environ.get("AIRLINE_FORK_PUSHES")
    assert given, "name a file of pushes, in the shape of GitHub's repository activity, in AIRLINE_FORK_PUSHES"
    pushes = json.loads(Path(given).expanduser().read_text(encoding="utf-8"))
    assert pushes, "the list of pushes is empty"
    wrong = pushed_unchecked(pushes, reports(), *_upstream_and_merges(fork, commit))
    assert not wrong, f"pushed before a passed history check covered it: {wrong}"


@pytest.mark.network
@pytest.mark.waits("the fork on GitHub with its branch pushed; GitHub's repository activity may ask for a credential, and then AIRLINE_FORK_PUSHES holds a saved copy")
def test_no_push_to_github_came_before_its_history_check(fork: Path, commit: str) -> None:
    status, pushes = github.read(f"repos/{support.REPO}/activity?per_page=100")
    assert status == 200, f"GitHub answered {status} for the fork's activity"
    wrong = pushed_unchecked(pushes, reports(), *_upstream_and_merges(fork, commit))
    assert not wrong, f"pushed before a passed history check covered it: {wrong}"
