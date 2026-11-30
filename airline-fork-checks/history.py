"""The check a fork's own commits pass before any of them is pushed.

A fork of a public repository is public from its first second, and so is every branch pushed to
it. So the commits the fork adds on top of upstream are read here, each one's message and each
line it adds, before a push:

    keys        text shaped like a provider's key, a private-key block, a key file, a password
    places      an absolute path of somebody's machine, or this machine's name
    words       words a public repository does not carry (kept here as digests, so this file
                does not carry them either), a section sign, a line crediting a writing tool
    identity    each commit authored, committed and signed by the maintainer; a merge made on
                GitHub committed and signed by GitHub, adding no change of its own

Upstream's own commits are not read: they are public already and are never rewritten.

    python history.py --fork <checkout> --commit <commit> --out <report.json>

writes the report (the range, the commits, the time, every hit) and exits 1 when there is a hit.
The report is what is filed before the first push.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import socket
import sys
from pathlib import Path
from typing import Any

import support

WITHHELD = frozenset(json.loads((support.HERE / "withheld_words.json").read_text(encoding="utf-8")))

KEY_SHAPES = (
    ("an OpenAI key", re.compile(r"\bsk-(?!ant-)[A-Za-z0-9_-]{20,}")),
    ("an Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("an AWS key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("a Google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("a Groq key", re.compile(r"\bgsk_[A-Za-z0-9]{20,}")),
    ("an xAI key", re.compile(r"\bxai-[A-Za-z0-9]{20,}")),
    ("a private-key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a password or key given a value", re.compile(
        r"""(?i)\b(pass(word|wd)?|secret|api[_-]?key|auth[_-]?token)\b\s*[:=]\s*["'][^"'\s${}<>]{6,}["']""")),
)
KEY_FILES = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|id_(rsa|dsa|ecdsa|ed25519)|credentials(\.json)?|\.netrc)$")
PLACES = re.compile(r"(/Users/|/home/|/var/folders/|/private/var/|/tmp/|[A-Za-z]:\\Users\\)")
CREDITS = re.compile(r"(?i)(co-authored-by:|generated (with|by) |\U0001F916|\b(written|authored|created|made) (with|by) (an? )?"
                     r"(ai|llm|claude|chatgpt|copilot|gemini|codex)\b)")
SECTION_SIGN = chr(0xA7)
_ATOM = re.compile(r"[A-Za-z0-9]+")
#: The repository's own name, upstream's and the fork's, which is read as one word.
_OWN_NAME = re.compile(r"(?i)openai[-_]cs[-_]agents[-_]demo")


def _digest(text: str) -> str:
    return hashlib.sha256(text.lower().encode("utf-8")).hexdigest()


def withheld_in(text: str) -> list[str]:
    """The runs of one to three words in `text`, joined as they stand, whose digest is withheld.
    A run is joined by the one character between its words: a space, `-`, `_`, `/` or `.`. The
    repository's own name is one word and is not looked inside."""
    found: list[str] = []
    text = _OWN_NAME.sub(lambda m: " " * len(m.group()), text)
    atoms = [(m.start(), m.end()) for m in _ATOM.finditer(text)]
    for i, (start, _) in enumerate(atoms):
        for j in range(i, min(i + 3, len(atoms))):
            if j > i:
                between = text[atoms[j - 1][1]:atoms[j][0]]
                if between not in (" ", "-", "_", "/", "."):
                    break
            run = text[start:atoms[j][1]]
            if _digest(run) in WITHHELD and run not in found:
                found.append(run)
    return found


def machine_names() -> list[str]:
    names = {socket.gethostname(), socket.gethostname().split(".")[0]}
    return sorted(name for name in names if len(name) >= 4 and name.lower() not in ("localhost",))


def text_hits(text: str) -> list[str]:
    """What one line of a message or of a diff holds that a commit may not."""
    hits = [what for what, shape in KEY_SHAPES if shape.search(text)]
    if PLACES.search(text):
        hits.append("an absolute path")
    hits += [f"this machine's name ({name})" for name in machine_names() if name.lower() in text.lower()]
    hits += [f"a withheld word ({word})" for word in withheld_in(text)]
    if SECTION_SIGN in text:
        hits.append("a section sign")
    if CREDITS.search(text):
        hits.append("a line crediting a writing tool")
    return hits


def identity_hits(repo: Path, commit: str) -> list[str]:
    """What is wrong with who made one commit and how it is signed."""
    raw = support.git(repo, "cat-file", "commit", commit)
    head = raw.split("\n\n", 1)[0]
    author, committer = (tuple(support.git(repo, "show", "-s", f"--format=%{who}n\t%{who}e", commit).strip().split("\t"))
                         for who in ("a", "c"))
    parents = support.git(repo, "show", "-s", "--format=%P", commit).split()
    hits = []
    if not re.search(r"(?m)^gpgsig(-sha256)? ", head):
        hits.append("not signed")
    if len(parents) > 1 and committer == support.GITHUB:
        if len(parents) != 2:
            hits.append("a merge of more than two parents")
        elif support.git(repo, "rev-parse", f"{commit}^{{tree}}") != support.git(repo, "rev-parse", f"{parents[1]}^{{tree}}"):
            hits.append("a merge whose files are not the merged branch's")
        return hits
    if author != support.AUTHOR:
        hits.append(f"authored by {author[0]} <{author[1]}>")
    if committer != support.AUTHOR:
        hits.append(f"committed by {committer[0]} <{committer[1]}>")
    return hits


def commit_hits(repo: Path, commit: str) -> list[dict[str, str]]:
    hits = [{"commit": commit, "where": "identity", "what": what} for what in identity_hits(repo, commit)]
    for number, line in enumerate(support.git(repo, "show", "-s", "--format=%B", commit).splitlines(), start=1):
        hits += [{"commit": commit, "where": f"message line {number}", "what": what} for what in text_hits(line)]
    parents = support.git(repo, "show", "-s", "--format=%P", commit).split()
    if len(parents) > 1:
        return hits          # a merge adds no line of its own: identity_hits holds it to that
    for name in support.git(repo, "show", "--format=", "--name-only", "--diff-filter=AMR", commit).splitlines():
        if KEY_FILES.search(name):
            hits.append({"commit": commit, "where": name, "what": "a key file"})
        hits += [{"commit": commit, "where": name, "what": f"{what} in the file's name"} for what in text_hits(name)]
    path = ""
    for line in support.git(repo, "show", "--format=", "--unified=0", "--no-color", "--text", commit).splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            hits += [{"commit": commit, "where": path, "what": what} for what in text_hits(line[1:])]
    return hits


def check(repo: Path, commit: str) -> dict[str, Any]:
    """The report for the commits the fork adds up to `commit`."""
    tip = support.git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").strip()
    commits = support.commits_on_top(repo, tip)
    hits = [hit for one in commits for hit in commit_hits(repo, one)]
    if not support.git_ok(repo, "merge-base", "--is-ancestor", support.UPSTREAM_COMMIT, tip):
        hits.append({"commit": tip, "where": "history", "what": "upstream's commit is not an ancestor"})
    return {
        "format": "fork-history-check/1",
        "range": f"{support.UPSTREAM_COMMIT}..{tip}",
        "upstream_commit": support.UPSTREAM_COMMIT,
        "tip": tip,
        "commits": commits,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hits": hits,
        "passed": not hits,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the commits a fork adds before any is pushed.")
    parser.add_argument("--fork", required=True, help="a checkout of the fork")
    parser.add_argument("--commit", default="HEAD", help="the commit to check up to (default: HEAD)")
    parser.add_argument("--out", required=True, help="where the report is written")
    given = parser.parse_args(argv)
    report = check(Path(given.fork).expanduser().resolve(), given.commit)
    Path(given.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for hit in report["hits"]:
        print(f"{hit['commit'][:12]}  {hit['where']}: {hit['what']}")
    print(f"{len(report['commits'])} commits checked, {len(report['hits'])} hits; report written to {given.out}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
