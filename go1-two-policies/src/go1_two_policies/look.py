"""The failure rule tried on the published tracks, before it judges anything new: the one look, and the falls check.

Both read tracks of the two published sweeps, which lie outside this folder, and both call the rule
exactly as a start does. The look reads 32 rollouts of the first policy on one easy condition, where
the published count says nobody fell, and asks that the rule finds at least 31 of them walking. The
falls check reads every published rollout and asks that every published fall is a fall by this rule.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np

from . import records, rule, settled

ADDRESS = "https://github.com/poisson-labs/examples"
FORWARD = settled.MOTIONS["forward"]        # the published sweeps asked for a forward walk at 1 m/s


def code_commit(folder: Path) -> str | None:
    """The last commit of the public main branch, along its own line, that changed a code file; None if it cannot be read.

    The branch is fetched from its public address with no login."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    git = ["git", "-C", str(folder), "-c", "credential.helper="]
    try:
        fetched = subprocess.run([*git, "fetch", "-q", "--no-tags", ADDRESS, "main"], capture_output=True, text=True, env=env)
        if fetched.returncode != 0:
            return None
        said = subprocess.run([*git, "log", "-1", "--first-parent", "--format=%H", "FETCH_HEAD", "--", *records.CODE_ROOTS],
                              capture_output=True, text=True, env=env)
    except OSError:
        return None
    commit = said.stdout.strip()
    return commit if said.returncode == 0 and len(commit) == 40 else None


def _measured(tracks, column: int) -> dict:
    """The rule's measurements of one column of a published tracks file. Arrays there are [step, column]."""
    return rule.measure(tracks["x"][:, column], tracks["y"][:, column], tracks["torso_z"][:, column], tracks["roll"][:, column],
                        tracks["pitch"][:, column], tracks["yaw"][:, column], tracks["contacts"][:, column, :],
                        ~tracks["diverged"][:, column], FORWARD)


def walked(folder: Path) -> tuple[int, int]:
    """The one look: how many of the 32 published rollouts walked by the rule, and of how many. Opens one file."""
    first, last = settled.LOOK_COLUMNS
    with np.load(Path(folder) / settled.LOOK_FILE) as file:
        tracks = {name: file[name] for name in ("x", "y", "torso_z", "roll", "pitch", "yaw", "contacts", "diverged")}
    count = sum(1 for column in range(first, last) if rule.outcome(_measured(tracks, column), FORWARD) == "walked")
    return count, last - first


def falls(folder: Path) -> dict:
    """One published sweep: its published falls, the rule's falls, and the published falls the rule does not find in time.

    A published fall is the first step at which the body's up direction pointed below level. It is found when the rule
    calls a fall at that step or before it."""
    out = {"published": 0, "by_rule": 0, "published_not_by_rule": 0}
    for path in sorted(Path(folder).glob("tracks-*.npz")):
        with np.load(path) as file:
            tracks = {name: file[name] for name in ("x", "y", "torso_z", "upz", "roll", "pitch", "yaw", "contacts", "diverged")}
        tipped = tracks["upz"] < 0.0
        for column in range(tipped.shape[1]):
            published = int(np.argmax(tipped[:, column])) + 1 if tipped[:, column].any() else 0
            by_rule = _measured(tracks, column)["fall_step"]
            out["published"] += published > 0
            out["by_rule"] += by_rule > 0
            out["published_not_by_rule"] += published > 0 and not 0 < by_rule <= published
    return {name: int(value) for name, value in out.items()}


def rule_sha256() -> str:
    """The hash of the rule's own file, as it ran."""
    return records.sha256(Path(rule.__file__).read_bytes())
