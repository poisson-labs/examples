"""Record conversations of a tree of the fork through the lab's harness, with no model.

`record(tree, work, ...)` copies the tree, points the copy's host rows at the scripted provider
(`standin.py`), and runs Prove's sweep of the lab's rollout through the lab's gateway in record
mode, then seals the tapes. It gives back what the run left: the sealed tapes, Prove's rows, and
every request the provider got. The gateway is handed two made-up words in place of keys; no key is read from the machine
and nothing leaves 127.0.0.1.

It needs `poisson_labs` (with its harness), `poisson_prove` and the fork's own packages in the
environment the checks run in.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from standin import Provider

SALT = "5eed5eed5eed5eed"
MADE_UP_WORD = "scripted-provider-word"
HIDDEN = ("KEY", "TOKEN", "SECRET", "PROXY", "OPENAI", "ANTHROPIC")
GIT = {"GIT_AUTHOR_NAME": "Checks", "GIT_AUTHOR_EMAIL": "checks@example.test", "GIT_COMMITTER_NAME": "Checks",
       "GIT_COMMITTER_EMAIL": "checks@example.test", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


@dataclass
class Recorded:
    """One recorded side: `folder` holds its sealed tapes and their manifest, `tapes` is
    `[(header, exchanges)]`, `rows` Prove's rows."""

    repo: Path
    store: Path
    run: str
    folder: Path
    tapes: list[tuple[dict[str, Any], list[dict[str, Any]]]]
    rows: list[dict[str, Any]]
    requests: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def by_scenario(self) -> dict[str, list[dict[str, Any]]]:
        held: dict[str, list[dict[str, Any]]] = {}
        for row in self.rows:
            held.setdefault(row["config"]["scenario"], []).append(row)
        return held


def _git(folder: Path, *args: str) -> None:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env={**os.environ, **GIT})
    assert done.returncode == 0, done.stderr


def record(tree: Path, work: Path, *, replicates: int = 1, scenarios: list[str] | None = None,
           edit: Any = None, side: str = "base") -> Recorded:
    """Record `replicates` conversations of each scenario of the tree at `tree`. `edit(repo)`
    changes the copy before it is run (the planted change, or a planted mistake)."""
    from poisson_labs import runs, tape

    repo = work / side / "repo"
    shutil.copytree(tree, repo, ignore=shutil.ignore_patterns(".git"))
    if edit is not None:
        edit(repo)
    provider = Provider()
    try:
        setup = repo / "poisson.toml"
        text = setup.read_text(encoding="utf-8")
        text, pointed = re.subn(r'(?m)^url\s*=\s*"https://api\.(openai|anthropic)\.com[^"]*"', f'url = "{provider.url}"', text)
        assert pointed >= 2, "the setup file names a host row for the agents' provider and for the customer's"
        setup.write_text(text, encoding="utf-8")
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "the tree under check")
        job = work / side / "job"
        job.mkdir(parents=True)
        store = work / side / "store"
        gateway = tape.gateway(mode="record", folder=job, side=side, pinned_date="2026-11-28",
                               environ={tape.SETUP_VARIABLE: str(setup), "OPENAI_API_KEY": MADE_UP_WORD,
                                        "ANTHROPIC_API_KEY": MADE_UP_WORD})
        try:
            sweep = runs.write(job / "sweep", setup=setup, code=repo, scenarios=scenarios, replicates_=replicates, cost=None)
            assert sweep is not None, "the setup file cannot be read"
            env = {k: v for k, v in os.environ.items() if not any(word in k.upper() for word in HIDDEN)}
            env.update({**gateway.environ, "PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "*"})
            ran = subprocess.run([sys.executable, "-m", "poisson_prove", "sweep", str(sweep), "--json", "--yes", "--name", side,
                                  "--store", str(store), "--replicates", str(replicates), "--salt", SALT, "--max-mde", "1"],
                                 cwd=str(repo), env=env, capture_output=True, text=True)
        finally:
            gateway.close()
        assert ran.returncode == 0, (ran.stdout[-2000:], ran.stderr[-4000:])
        run = next(p.name for p in sorted(store.iterdir()) if (p / "manifest.json").is_file())
        rows = runs.rows(store, run)
        tape.seal(folder=job, side=side, rows=rows, run=run, salt=runs.salt(store, run))
        folder = job / "tapes" / side
        tapes = [tape.read_tape(p) for p in tape.tapes_in(folder)]
        return Recorded(repo, store, run, folder, tapes, rows, list(provider.requests))
    finally:
        provider.close()
