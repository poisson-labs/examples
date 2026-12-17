"""Run conversations of a copy of the folder through the lab's harness, with no model.

`record(folder, work, scenarios=, probe=)` copies the folder, points the copy's host rows at the
scripted provider (`provider.py`), puts the probe module (if one is given) in the copy's `src`
as `repair_desk_probe` with a first rule that calls its `seen`, and runs Prove's sweep of the
lab's rollout through the lab's gateway in record mode, one conversation per scenario. The
gateway is handed made-up words in place of keys; no key is read from the machine and nothing
leaves 127.0.0.1. It needs poisson-labs, with its harness, and poisson-prove.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import support
from provider import Provider

SALT = "5eed5eed5eed5eed"
#: What the gateway may count against, for replies that cost nothing: the scripted provider reports
#: a few hundred tokens a call.
CAP_USD = "1.00"
MADE_UP_WORD = "scripted-provider-word"
HIDDEN = ("KEY", "TOKEN", "SECRET", "PROXY", "OPENAI", "ANTHROPIC")
GIT = {"GIT_AUTHOR_NAME": "Checks", "GIT_AUTHOR_EMAIL": "checks@example.test", "GIT_COMMITTER_NAME": "Checks",
       "GIT_COMMITTER_EMAIL": "checks@example.test", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
PROVIDERS = ("https://api.openai.com", "https://api.anthropic.com")
PROBE_RULE = '[[rule]]\noutcome = "unresolved"\nwhen = "custom"\ntarget = "repair_desk_probe:seen"\n\n'
COPIED = shutil.ignore_patterns(".git", ".venv", "venv", ".poisson", "__pycache__", ".pytest_cache", "tests", "*.egg-info", "build", "dist")


@dataclass
class Recorded:
    store: Path
    run: str
    rows: list[dict[str, Any]]
    requests: list[tuple[str, dict[str, Any]]]

    def outcomes(self) -> dict[str, list[str]]:
        held: dict[str, list[str]] = {}
        for row in self.rows:
            held.setdefault(row["config"]["scenario"], []).append(str(row.get("outcome")))
        return held


def _git(folder: Path, *args: str) -> None:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env={**os.environ, **GIT})
    assert done.returncode == 0, done.stderr


def record(folder: Path, work: Path, *, scenarios: list[str], probe: str | None = None) -> Recorded:
    from poisson_labs import runs, tape

    repo = work / "repair-desk"
    shutil.copytree(folder, repo, ignore=COPIED)
    setup = repo / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    if probe is not None:
        (repo / "src" / "repair_desk_probe.py").write_text(probe, encoding="utf-8")
        first = text.index("[[rule]]")
        text = text[:first] + PROBE_RULE + text[first:]
    provider = Provider()
    try:
        hosts = "|".join(re.escape(url) for url in PROVIDERS)
        text, pointed = re.subn(rf'(?m)^url\s*=\s*"(?:{hosts})[^"]*"', f'url = "{provider.url}"', text)
        assert pointed == 2, "the setup file names a host row for the desk's provider and one for the customer's"
        setup.write_text(text, encoding="utf-8")
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "the folder under check")
        job = work / "job"
        job.mkdir(parents=True)
        store = work / "store"
        gateway = tape.gateway(mode="record", folder=job, side="base", pinned_date=support.DAY, cap_usd=CAP_USD,
                               environ={tape.SETUP_VARIABLE: str(setup), "OPENAI_API_KEY": MADE_UP_WORD,
                                        "ANTHROPIC_API_KEY": MADE_UP_WORD})
        try:
            sweep = runs.write(job / "sweep", setup=setup, code=repo, scenarios=scenarios, replicates_=1, cost=None)
            assert sweep is not None, "the setup file cannot be read"
            env = {k: v for k, v in os.environ.items() if not any(word in k.upper() for word in HIDDEN)}
            env.update({**gateway.environ, "PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "*"})
            ran = subprocess.run([sys.executable, "-m", "poisson_prove", "sweep", str(sweep), "--json", "--yes", "--name", "base",
                                  "--store", str(store), "--replicates", "1", "--salt", SALT, "--max-mde", "1"],
                                 cwd=str(repo), env=env, capture_output=True, text=True)
        finally:
            gateway.close()
        assert ran.returncode == 0, (ran.stdout[-2000:], ran.stderr[-4000:])
        run = next(p.name for p in sorted(store.iterdir()) if (p / "manifest.json").is_file())
        return Recorded(store, run, runs.rows(store, run), list(provider.requests))
    finally:
        provider.close()
