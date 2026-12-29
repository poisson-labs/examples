"""What each command on Modal is held to before it does anything.

Every refusal is raised here, before a line is written in the ledger and before Modal is asked for
anything that can cost. The four functions at the end hold each command's questions in the order they
are asked, and the first one that is not met is the one that is printed.

The sealed list is read here too. `check_seal` is the only way to a `Seal` on this computer, and
`public_seal` the only way to one in the container. The rows of the setup check and of the 49
conditions are made from a `Seal` and from nothing else.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import subprocess
import tempfile
import zlib
from pathlib import Path

from . import conditions, ledger, records, settled
from .ledger import Refused
from .look import ADDRESS

IN_THE_REPO = "go1-two-policies"        # this folder's place in the public repository
LOCK, MODEL = "requirements-gpu.lock", "robot-model.json"
IMAGE_FILE = "src/go1_two_policies/simulator/image.py"
FROZEN = tuple(f"src/go1_two_policies/{name}.py" for name in ("settled", "rule", "conditions", "setup_check", "reading"))
POLICIES = {run: f"policies/{run}.f32" for run in conditions.RUNS}
POLICY_LIST = "policies/policies.json"
CHECKS, LOOK, FALLS = "record/checks.json", "record/look.json", "record/falls.json"
SETUP = ("start-2", "start-2-repeat")   # the setup check, and its one repeat


# ---------------------------------------------------------------- git

def _git(folder, *args, timeout: float | None = None) -> subprocess.CompletedProcess:
    """One git command in a folder, with no login helper and no question on the screen."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(["git", "-C", str(folder), "-c", "credential.helper=", *args], capture_output=True, env=env, timeout=timeout)
    except OSError:
        raise Refused("git could not be run. Install git, and run this again.") from None


def _blob(data: bytes) -> str:
    """The name git gives to a file's bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _is_code(path: str) -> bool:
    return path.split("/")[0] in records.CODE_ROOTS and "__pycache__" not in path.split("/")


class Here:
    """The example's folder as one command finds it: its files, each read once and held to its form, and its history."""

    def __init__(self, folder: Path | None = None):
        self.folder = Path.cwd() if folder is None else Path(folder)
        self.public: str | None = None          # the tip of the public main branch, once it was fetched
        self._bytes: dict = {}
        self._values: dict = {}
        self._trees: dict = {}
        self._code: list[str] | None = None

    # ---- files
    def bytes(self, file: str) -> bytes | None:
        """A file's bytes as they were the first time this command asked for them; None when it was not there.

        Everything a command checks, hashes, writes in the ledger and tells the container comes from this one read."""
        if file not in self._bytes:
            at = self.folder / file
            self._bytes[file] = at.read_bytes() if at.is_file() else None
        return self._bytes[file]

    def value(self, file: str, form):
        """A JSON file of the folder, held to its form; None when it is not there."""
        if file not in self._values:
            data = self.bytes(file)
            try:
                self._values[file] = None if data is None else records.parse(data, form, file)
            except records.WrongForm as wrong:
                raise Refused(str(wrong)) from None
        return self._values[file]

    def sha(self, file: str) -> str | None:
        data = self.bytes(file)
        return None if data is None else records.sha256(data)

    def code_files(self) -> list[str]:
        """The code files of the folder, listed once."""
        if self._code is None:
            self._code = records.code_files(self.folder)
        return self._code

    def listed_sha256(self, paths) -> str:
        """The hash of a list of files, as `records.listed_sha256` gives it, from the bytes this command read."""
        lines = []
        for path in sorted(paths, key=lambda p: p.encode()):
            if self.bytes(path) is None:
                raise Refused(f"{path} is missing.")
            lines.append(f"{self.sha(path)}  {path}\n")
        return records.sha256("".join(lines))

    def code_sha256(self) -> str:
        return self.listed_sha256(self.code_files())

    def start(self, record: str, n: int, name: str | None = None):
        """The record of a start in a folder of results; None when it has none."""
        return self.value(f"{record}/{name or f'start-{n}'}.json", records.start_form(n))

    # ---- history
    def git(self, *args) -> str | None:
        """What a git command prints, or None when it fails."""
        done = _git(self.folder, *args)
        return done.stdout.decode(errors="replace").strip() if done.returncode == 0 else None

    def commits(self, *args) -> list[str]:
        """The commits that `git log` lists, newest first."""
        said = self.git("log", "--format=%H", *args)
        if said is None:
            raise Refused("this folder's history could not be read. It must be a git clone: git clone " + ADDRESS)
        return said.split()

    def tree(self, commit: str) -> dict:
        """Every file of this folder in a commit, with the name git gives to its bytes."""
        if commit not in self._trees:
            done = _git(self.folder, "ls-tree", "-r", "-z", commit)
            if done.returncode != 0:                # a list that cannot be read is not an empty one
                raise Refused(f"git could not list the files of commit {commit[:12]} in this clone. Check the clone with: git fsck")
            listed = done.stdout.decode(errors="surrogateescape").split("\0")
            self._trees[commit] = {path: head.split()[2] for head, _, path in (x.partition("\t") for x in listed if x)}
        return self._trees[commit]

    def bytes_at(self, commit: str, file: str) -> bytes | None:
        """A file of a commit of the public main branch. None only when the commit's own list does not hold it."""
        if file not in self.tree(commit):
            return None
        done = _git(self.folder, "cat-file", "blob", f"{commit}:./{file}")
        if done.returncode != 0:
            raise Refused(f"{file} is on the public main branch, and git could not read it in this clone. Check the clone with: git fsck")
        return done.stdout

    def public_bytes(self, file: str) -> bytes | None:
        """A file as the public main branch holds it now; None when it does not."""
        self.fetch()
        return self.bytes_at(self.public, file)

    def as_committed(self, file: str, commit: str = "HEAD") -> bool:
        data = self.bytes(file)
        return data is not None and self.tree(commit).get(file) == _blob(data)

    def code_differs(self, commit: str | None) -> str | None:
        """The first code file, by its path, that is not here as a commit holds it; None when all are."""
        there = {path for path in (self.tree(commit) if commit else {}) if _is_code(path)}
        for path in sorted({*self.code_files(), *there}, key=lambda p: p.encode(errors="surrogateescape")):
            if path not in there or not self.as_committed(path, commit):
                return path
        return None

    def fetch(self) -> None:
        """Read the public main branch from its public address."""
        if self.public is None:
            done = _git(self.folder, "fetch", "-q", "--no-tags", ADDRESS, "main")
            tip = self.git("rev-parse", "-q", "--verify", "FETCH_HEAD^{commit}") if done.returncode == 0 else None
            if tip is None:
                raise Refused(f"the public main branch could not be read from {ADDRESS}. Check the network, and run this again.")
            self.public = tip

    def code_commit(self) -> str | None:
        """The last commit of the public main branch, along its own line, that changed a code file."""
        self.fetch()
        return (self.commits("-1", "--first-parent", self.public, "--", *records.CODE_ROOTS) or [None])[0]


# ---------------------------------------------------------------- the folder, its code and its files

def _forms(here: Here, listed) -> None:
    """Every record the command will read is in its form. One that is not there is told by the question that needs it."""
    for file, form in listed:
        here.value(file, form)


def _policies(here: Here) -> None:
    from . import policy_file

    for file in POLICIES.values():
        data = here.bytes(file)             # the bytes that are hashed and compared later, judged here
        if data is not None:
            try:
                policy_file.arrays(data)
            except ValueError:
                raise Refused(f"{file} is not a policy file: expected {policy_file.BYTES:,} bytes of plain numbers.") from None


def _runs_from_here(here: Here) -> None:
    if Path(__file__).resolve().parent != (here.folder / "src" / "go1_two_policies").resolve():
        raise Refused("this command is running from an installed copy, not from this folder. Install with: pip install -e '.[start]'")


def _can_be_written(here: Here, record: str = "record") -> None:
    """The example's folder and the folder of results can be written. A start that cannot keep its result is paid for all the same."""
    into = here.folder / record
    ours = record == "record"
    if into.is_symlink():                       # to a folder, to a file or to nothing: what is moved in must land in this folder
        raise Refused(f"{record} is a link in this folder, and " + ("the ledger and the results are not kept through a link. Make it a folder "
                      "of its own." if ours else "results are not kept through a link. Remove the link, or take another name."))
    if into.exists() and not into.is_dir():
        raise Refused(f"{record} is a file in this folder, so results cannot be kept in {record}/. Take another name, such as mine.")
    if not os.access(here.folder, os.W_OK | os.X_OK):
        raise Refused("this folder cannot be written to, so nothing could be kept in it. Make it writable.")
    if into.is_dir() and not os.access(into, os.W_OK | os.X_OK):
        raise Refused(f"{record}/ cannot be written to, so " + ("the ledger and the results could not be kept in it. Make it writable." if ours else
                                                                 "results could not be kept in it. Make it writable, or take another name."))


def _whole_history(here: Here) -> None:
    said = here.git("rev-parse", "--is-shallow-repository")
    if said is None:
        raise Refused(f"this folder is not in a git clone, so its history cannot be read. Run: git clone {ADDRESS}")
    if said == "true":
        raise Refused("this clone does not have the full history. Run: git fetch --unshallow")


def _code_committed(here: Here) -> None:
    path = here.code_differs("HEAD")
    if path:
        raise Refused(f"{path} is not committed.")


def _nothing_that_decides_a_result_changed(here: Here, lines: list[dict]) -> None:
    first = ledger.tries(lines, 1)[:1]
    if first and first[0]["frozen_sha256"] != here.listed_sha256(FROZEN):
        raise Refused("a file that decides a result has changed since the first start 1. This goes to a person. "
                      "Only the simulator's wiring and the launcher may be fixed.")


def _code_is_public(here: Here) -> None:
    commit = here.code_commit()
    path = here.code_differs(commit)
    if path:
        raise Refused(f"the code here is not the code on the public main branch: {path}. Merge it first.")
    if here.git("merge-base", "--is-ancestor", commit, "HEAD") is None:
        raise Refused("this branch does not hold the public main branch's last code commit. Take main into it first.")


def _lock_file(here: Here) -> None:
    if here.bytes(LOCK) is None:
        raise Refused(f"{LOCK} is missing or does not match its recorded hash.")
    if not here.as_committed(LOCK):
        raise Refused(f"{LOCK} is not committed.")


def _recorded_files(here: Here) -> None:
    """The policies, the lock file and the robot model's list are the recorded ones, and are committed."""
    listed = here.value(POLICY_LIST, records.POLICIES)
    if listed is None:
        raise Refused(f"{POLICY_LIST} is missing or does not match its recorded hash.")
    model = here.value(MODEL, records.MODEL)
    lines = "" if model is None else "".join(f"{f['sha256']}  {f['path']}\n" for f in model["files"])
    right = {**{file: here.sha(file) == listed[run]["sha256"] for run, file in POLICIES.items()},
             LOCK: here.bytes(LOCK) is not None,
             MODEL: model is not None and records.sha256(lines) == model["sha256"]}
    for file, is_right in right.items():
        if not is_right:
            raise Refused(f"{file} is missing or does not match its recorded hash.")
    for file in (*right, POLICY_LIST):
        if not here.as_committed(file):
            raise Refused(f"{file} is not committed.")


def _small_records(here: Here) -> None:
    """The one look, the falls check and the tests' own run: there, passed, and made with the code that is here."""
    look, falls, checks = here.value(LOOK, records.LOOK), here.value(FALLS, records.FALLS), here.value(CHECKS, records.CHECKS)
    rule = here.sha("src/go1_two_policies/rule.py")
    passed = {
        LOOK: look is not None and look["rule_sha256"] == rule and look["walked"] >= settled.LOOK_LEAST_WALKED,
        FALLS: falls is not None and falls["rule_sha256"] == rule and falls["passed"],
        CHECKS: checks is not None and checks["code_sha256"] == here.code_sha256()
        and [c["name"] for c in checks["checks"]] == settled.STORED_CHECKS and all(c["passed"] and c["plant_failed"] for c in checks["checks"]),
    }
    for file, is_right in passed.items():
        if not is_right:
            raise Refused(f"{file} is missing, has not passed, or was made with other code.")


# ---------------------------------------------------------------- the sealed list, and its history

def _ever_held(here: Here, *tips: str) -> list[str]:
    """Every commit that touches the sealed file, merges that changed it among them, the first one first."""
    return here.commits("--full-history", "--topo-order", "-m", *tips, "--", conditions.FILE)[::-1]


def _start_1_is_not_over(here: Here) -> None:
    here.fetch()
    if _ever_held(here, here.public):
        raise Refused("the list of conditions is public, so start 1 is over. A change now is a new example.")
    if (here.folder / conditions.FILE).exists() or _ever_held(here, "HEAD", here.public):
        raise Refused("conditions.json is written here, or a commit of this branch holds it, so start 1 is over on this branch. "
                      "It is not public yet: to run start 1 again, cut a new branch from the commit before it, or delete the file "
                      "if it was never committed.")


def _nothing_is_sealed(here: Here) -> None:
    if (here.folder / conditions.FILE).exists() or here.public_bytes(conditions.FILE) is not None:
        raise Refused("conditions.json already exists.")
    held = _ever_held(here, "HEAD", here.public)
    if held:
        raise Refused(f"commit {held[0][:7]} already touched conditions.json, and a seal must be the first commit that ever holds it. "
                      "Cut a new branch from the commit before it.")


def _one_public_commit(here: Here) -> str:
    """The commit that sealed the list: the only one on the public main branch that ever touched it."""
    here.fetch()
    file, tip = conditions.FILE, here.public
    ever = _ever_held(here, tip)
    if not ever:
        raise Refused("this start needs the sealed file, and conditions.json is not on the public main branch.")
    touching = here.commits("--full-history", "--no-merges", tip, "--", file)
    added = here.commits("--full-history", "--no-merges", "--diff-filter=A", tip, "--", file)
    if len(touching) > 1 or (touching and added != touching):
        raise Refused(f"conditions.json was changed after it was sealed: {len(touching)} commits touch it.")
    sealed = here.tree(added[0]).get(file) if added else None
    if added and here.tree(tip).get(file) != sealed:
        raise Refused("conditions.json on the public main branch is not the file that was sealed.")
    for commit in ever:
        if not added or here.tree(commit).get(file) != sealed:
            raise Refused(f"conditions.json was changed inside merge commit {commit[:7]} after it was sealed.")
    return added[0]


def _is_the_sealed_list(here: Here) -> conditions.Seal:
    """The list is public, sealed by one commit, unchanged since, and here; the code and the files are the ones it names."""
    commit = _one_public_commit(here)
    raw = here.bytes(conditions.FILE)
    if raw is None or raw != here.bytes_at(commit, conditions.FILE):
        raise Refused("conditions.json here differs from the sealed one.")
    try:
        seal = conditions.Seal(raw, commit)
    except records.WrongForm as wrong:
        raise Refused(str(wrong)) from None
    except ValueError as wrong:
        raise Refused(f"conditions.json holds a list that is not right: {wrong}.") from None
    sealed = seal.value

    code = sealed["code"]["commit"]
    if code == commit or here.git("merge-base", "--is-ancestor", code, commit) is None:
        raise Refused("the code commit that conditions.json names does not come before the seal.")
    path = here.code_differs(code)
    if path or here.code_sha256() != sealed["code"]["sha256"]:
        raise Refused(f"the code differs from the code that was sealed: {path or 'its hash in conditions.json'}.")

    named = {**{file: sealed["policies"][run]["sha256"] for run, file in POLICIES.items()},
             POLICY_LIST: sealed["files"]["policies_list_sha256"], LOCK: sealed["lock"]["sha256"], MODEL: sealed["robot_model"]["sha256"],
             LOOK: sealed["files"]["look_sha256"], FALLS: sealed["files"]["falls_sha256"]}
    for file, sha in named.items():
        if here.sha(file) != sha:
            raise Refused(f"{file} differs from what was sealed.")
    return seal


def start_1_not_whole(value: dict) -> str | None:
    """The part of a start 1's record that is not whole, or None.

    Its result names the six checks, says passed only when all did, counts the rule's rollouts as 200 and holds the rule's
    check to that count and the pass mark. Its batches are the two that start 1 runs, and its times are those of two
    batches and one save: each above zero, and small enough that the time a later start needs can be worked out. It ran
    on the GPU that is asked for, and did not end before it started. A record's own flags are not taken for any of this."""
    from . import rows

    result, marks = value["result"], settled.PASS_MARKS
    checks = result["checks"]
    if ([c["name"] for c in checks] != settled.START_1_CHECKS or result["passed"] != all(c["passed"] and c["plant_failed"] for c in checks)
            or result["rule_of"] != marks["rule_rollouts"] or not 0 <= result["rule_walked"] <= result["rule_of"]
            or checks[settled.START_1_CHECKS.index("rule")]["passed"] != (result["rule_walked"] >= marks["rule_least_walked"])):
        return "result"
    listed = rows.start_1_rows()
    first = sum(1 for r in listed if r["run"] == "v0")
    batch = lambda number, run, count: {"number": number, "runs": [run], "rollouts": count, "rows_sha256": None, "tracks_sha256": None}
    if value["batches"] != [batch(0, "v0", first), batch(1, "v1", len(listed) - first)]:
        return "batches"
    seconds = value["seconds"]
    times = [seconds["load"], *seconds["batches"], *seconds["saves"]]
    if (len(seconds["batches"]) != 2 or len(seconds["saves"]) != 1 or not all(t > 0 for t in times)
            or not math.isfinite(sum(times) * max(settled.BATCHES.values()))):
        return "seconds"
    if value["machine"]["gpu"] != settled.GPU:
        return "machine"
    if value["ended_at"] < value["started_at"]:         # both are written the same way, to the second
        return "times"
    return None


def _start_1_passed(here: Here, record: str, seal: conditions.Seal | None = None) -> dict:
    """Start 1 passed, on the code and the files that are here. `seal` is given for our own starts 2 and 3."""
    value = here.start(record, 1)
    passed = value is not None and value["result"]["passed"] and [c["name"] for c in value["result"]["checks"]] == settled.START_1_CHECKS \
        and all(c["passed"] and c["plant_failed"] for c in value["result"]["checks"])
    if not passed:
        raise Refused("start 1 has not passed.")
    what = start_1_not_whole(value)
    if what:
        raise Refused(f"{record}/start-1.json is not the record of a whole start 1: {what}.")
    same = {"code": value["code_sha256"] == here.code_sha256(), "settled file": value["settled_sha256"] == here.sha(FROZEN[0]),
            "policies": value["policies"] == _policies_here(here),
            "lock file": value["lock_sha256"] == here.sha(LOCK), "robot model": value["robot_model_sha256"] == here.sha(MODEL),
            "result": seal is None or here.sha(f"{record}/start-1.json") == seal.value["start_1"]["result_sha256"]}
    for what, is_same in same.items():
        if not is_same:
            raise Refused(f"start 1 has not passed on what is here: the {what} differs.")
    if seal is not None and here.sha(CHECKS) != seal.value["start_1"]["checks_sha256"]:
        raise Refused(f"{CHECKS} differs from what was sealed.")
    return value


def check_seal(here: Here | None = None, record: str = "record") -> conditions.Seal:
    """The sealed list, after everything that is asked of it and of start 1. Raises Refused with the first thing that is not so.

    Without `here`, the folder is the one the command runs in, and the public branch is the one fetched last."""
    if here is None:
        here = Here()
        here.public = here.git("rev-parse", "-q", "--verify", "FETCH_HEAD^{commit}")
    seal = _is_the_sealed_list(here)
    _start_1_passed(here, record, seal if record == "record" else None)
    return seal


def public_seal(given: bytes, commit: str) -> conditions.Seal | None:
    """In the container, which has no history: the list it was given, held to the one on the public main branch now.

    None when the public one is another. Raises ConnectionError when it cannot be read."""
    with tempfile.TemporaryDirectory(prefix="go1-public-") as folder:
        try:
            for args in (("init", "-q"), ("fetch", "-q", "--no-tags", "--depth", "1", ADDRESS, "main")):
                if _git(folder, *args, timeout=60).returncode != 0:
                    raise ConnectionError("the public main branch could not be read")
            there = _git(folder, "cat-file", "blob", f"FETCH_HEAD:{IN_THE_REPO}/{conditions.FILE}", timeout=60)
        except (Refused, subprocess.TimeoutExpired):
            raise ConnectionError("the public main branch could not be read") from None
    if there.returncode != 0:
        raise ConnectionError("the public main branch holds no sealed list")
    return conditions.Seal(given, commit) if there.stdout == given else None


# ---------------------------------------------------------------- the order of the starts

def _is_the_rollout_file(data: bytes | None, sha256: str) -> bool:
    try:
        return data is not None and records.sha256(records.ungz(data)) == sha256
    except (OSError, EOFError, ValueError, zlib.error):
        return False


def _setup_check(here: Here, record: str, seal_sha256: str | None) -> tuple[str, bool]:
    """Where the setup check stands: `not run`, `first failed`, `passed` or `over`. Every command that asks, asks here.

    With it, for our own run, whether each record of it and its rollout file are on the public main branch as they are
    here. What is public has happened, whatever a folder holds, so a record is read from there where the folder has none,
    and one that is in both places is the same in both. A record counts only when it is the attempt its name says, says
    passed when its three parts did and only then, is of this seal, and has the rollout file it names. One that ended
    without a result was not an attempt."""
    ours, found, public = record == "record", {}, True
    for name, attempt in zip(SETUP, ("first", "repeat")):
        file, rollouts = f"{record}/{name}.json", f"{record}/{name}-rollouts.csv.gz"
        local, there = here.bytes(file), here.public_bytes(file) if ours else None
        if local is None and there is None:
            continue
        if local is not None and there is not None and local != there:
            raise Refused(f"{file} here is not the one on the public main branch.")
        try:
            value = here.start(record, 2, name) or records.parse(there, records.start_form(2), file)
        except records.WrongForm as wrong:
            raise Refused(f"on the public main branch, {wrong}") from None
        result = value["result"]
        beside = here.public_bytes(rollouts) if there is not None else None       # a public record without its file is not public yet
        copies = ([here.bytes(rollouts)] if local is not None else []) + ([beside] if beside is not None else [])
        wrong = ("attempt" if result["attempt"] != attempt or value["rollouts_file"] != f"{name}-rollouts.csv.gz" else
                 "result" if result["passed"] != all(result[part]["passed"] for part in ("part_1", "part_2", "part_3")) else
                 "seal" if value["conditions_sha256"] != seal_sha256 else
                 "rollouts" if not all(_is_the_rollout_file(copy, value["rollouts_sha256"]) for copy in copies) else None)
        if wrong:
            raise Refused(f"{file} is not the record of a whole setup check: {wrong}.")
        found[name] = result["passed"]
        public = public and local is not None and beside is not None and here.bytes(rollouts) == beside
    first, repeat = (found.get(name) for name in SETUP)
    if repeat is not None and here.bytes(f"{record}/start-2.json") is None:
        raise Refused(f"the setup check {'passed' if repeat else 'failed'} on its repeat, and {record}/start-2.json, the first one that "
                      "failed, is not here. A repeat counts only with the failed first one beside it"
                      + (", here and on the public main branch." if ours else "."))
    if repeat is not None and first:
        raise Refused(f"the setup check has a repeat, {record}/start-2-repeat.json, and the first one beside it passed. A repeat counts "
                      "only after a first one that failed.")
    return ("not run" if first is None else "passed" if first or repeat else "first failed" if repeat is None else "over"), public


def _setup_check_passed(here: Here, record: str, seal: conditions.Seal) -> None:
    ours = record == "record"
    state, public = _setup_check(here, record, seal.sha256)
    if state != "passed" or (ours and not public):
        raise Refused("the setup check has not passed, or its result is not public yet." if ours else "the setup check has not passed.")


def _none_of_the_49() -> None:
    from . import rows

    number = rows.one_of_the_49(rows.start_1_rows())
    if number is not None:
        raise Refused(f"start 1 holds condition {number}, which is one of the new ones.")


def _setup_check_is_not_done(here: Here, record: str, seal_sha256: str | None) -> None:
    state, _ = _setup_check(here, record, seal_sha256)
    if state == "passed":
        raise Refused("the setup check is done. It is not run again.")
    if state == "over":
        raise Refused("the setup check failed twice. The example stops here.")


def _start_3_is_not_done(here: Here, record: str) -> None:
    """What is on the public main branch has happened, whatever a folder holds."""
    if here.start(record, 3) is not None or (record == "record" and here.public_bytes("record/start-3.json") is not None):
        raise Refused("start 3 is complete. It is not run twice.")


def _results_are_public(here: Here) -> None:
    if here.public_bytes("record/start-3.json") is None:
        raise Refused("a run of your own is for after the published one, and there are no published results yet.")


# ---------------------------------------------------------------- Modal, and the money

def _on_the_volume(cloud) -> list[str]:
    """The first thing asked of Modal, and at no cost: every path on the example's volume."""
    try:
        return cloud.read_volume()
    except Refused:
        raise
    except Exception:
        raise Refused("the Modal volume could not be read. Check: modal token new") from None


def _markers(paths) -> dict:
    """The starts whose containers left their marker on the volume, by id."""
    return {path.removeprefix("markers/").removesuffix(".json"): path for path in sorted(paths) if path.startswith("markers/")}


def _ledger_knows_the_volume(cloud, lines: list[dict]) -> dict:
    """Every start the volume holds a marker of is in this ledger. Returns those markers."""
    found = _markers(_on_the_volume(cloud))
    known = {x["start_id"] for x in lines if x["kind"] == "set-aside"}
    for this, path in found.items():
        if this not in known:
            raise Refused(f"the Modal volume holds a start that is not in this ledger: {path}.")
    return found


SECOND_TRY = 'go1 usage <dollars> "<what happened, and what changed>" --again {n}'


def _started_once(lines: list[dict], n: int) -> None:
    if not ledger.may_start(lines, n):
        raise Refused(f"start {n} was already started ({ledger.tries(lines, n)[-1]['start_id']}). A second try is the owner's to allow, "
                      f"with Modal's own figure: {SECOND_TRY.format(n=n)}")


def _has_its_image(here: Here, lines: list[dict]) -> None:
    if not ledger.image_built(lines, here.sha(LOCK), here.sha(IMAGE_FILE)):
        raise Refused("no image was built from this lock file and this image file. Run: go1 image")


def over_the_cap(lines: list[dict], *starts: int) -> str | None:
    """`$x, and the ledger would stand at $y, over the $5.0000 cap.` when these do not fit under it; None when they do."""
    amount = sum(ledger.set_aside_units(n) for n in starts)
    after = ledger.total(lines) + amount
    if after <= ledger.CAP:
        return None
    return f"${ledger.dollars(amount)}, and the ledger would stand at ${ledger.dollars(after)}, over the ${settled.CAP_USD} cap."


def _fits_the_cap(lines: list[dict], who: str, *starts: int) -> None:
    over = over_the_cap(lines, *starts)
    if over:
        raise Refused(f"{who} aside {over}")


def seconds_needed(start_1: dict, n: int) -> int:
    """How long a start's container would run at the speed start 1 measured, in whole seconds, rounded up."""
    seconds, count = start_1["seconds"], settled.BATCHES[n]
    first, later = seconds["batches"]
    return math.ceil(round(seconds["load"] + first + (count - 1) * later + count * seconds["saves"][0], 6))


def _fits_its_time(start_1: dict) -> None:
    for n in (2, 3):
        needed = seconds_needed(start_1, n)
        if needed > settled.LIMIT_S[n]:
            raise Refused(f"at start 1's speed start {n} needs about {needed:,} s, over its limit of {settled.LIMIT_S[n]:,} s.")


FIGURE_WAITS = "Modal's figure counts only once every app of this example has stopped and shows its cost."
START_WAITS = "Nothing more is started while one still runs: wait until modal app list shows it as stopped, then run this again."


def _every_app_stopped(cloud, so: str) -> None:
    """No app of this example is up, by Modal's own list. One that a killed command left may not be in this ledger or on the volume yet."""
    try:
        listed = cloud.list_apps()
    except Refused:
        raise
    except Exception:
        raise Refused("Modal's list of apps could not be read. Check: modal token new") from None
    for app in listed:
        if app["name"].startswith(ledger.APP) and app["state"] != "stopped":
            raise Refused(f"the app {app['name']} is not stopped yet. {so}")


def _figure_can_be_right(lines: list[dict], markers: dict, usd: str, again: int | None) -> None:
    if again and not ledger.tries(lines, again):
        raise Refused(f"start {again} has not been started, so there is no second try to allow.")
    last = ledger.figure(lines)
    if ledger.units(usd) < ledger.units(last):
        raise Refused(f"Modal's figure cannot be lower than the last one given, ${last}.")
    ran = any(x["kind"] == "set-aside" and x["start_id"] in markers for x in ledger.since_the_figure(lines))
    if ran and ledger.units(usd) == ledger.units(last):
        raise Refused(f"a container ran since the last figure, ${last}, so Modal's figure must be higher than that. "
                      "Read it again once the last app shows a cost of its own.")


# ---------------------------------------------------------------- what is here, by its hashes

def _policies_here(here: Here) -> dict:
    return {run: {"file": file, "sha256": here.sha(file)} for run, file in POLICIES.items()}


def hashes_of_a_start(here: Here) -> dict:
    """What a start's line in the ledger says was here."""
    return {"code_sha256": here.code_sha256(), "frozen_sha256": here.listed_sha256(FROZEN),
            "lock_sha256": here.sha(LOCK), "image_sha256": here.sha(IMAGE_FILE), "robot_model_sha256": here.sha(MODEL),
            "policies_sha256": here.listed_sha256(POLICIES.values())}


def what_the_container_is_told(here: Here, n: int, this: str, record: str, seal: conditions.Seal | None) -> dict:
    """What the container is handed, to hold what it was given to: it has no history of its own.

    Start 1 is told no seal, a start 1 of one's own neither: its rows are not in the sealed list.

    Where there is a seal, the hashes told are the sealed ones themselves. Our own start 1 has none yet, and is told
    the hashes of the bytes this command read and checked. No file is read again for this."""
    if seal:
        sealed = seal.value
        code_commit, code = sealed["code"]["commit"], sealed["code"]["sha256"]
        policies = {run: {"file": file, "sha256": sealed["policies"][run]["sha256"]} for run, file in POLICIES.items()}
        lock, model = sealed["lock"]["sha256"], sealed["robot_model"]["sha256"]
    else:
        code_commit, code, policies, lock, model = here.code_commit(), here.code_sha256(), _policies_here(here), here.sha(LOCK), here.sha(MODEL)
    if n == 1:
        seal = None
    repeat = n == 2 and _setup_check(here, record, seal.sha256)[0] == "first failed"
    return {"start": n, "start_id": this, "record": record, "attempt": "repeat" if repeat else "first",
            "code_commit": code_commit, "code_sha256": code, "settled_sha256": here.sha(FROZEN[0]), "policies": policies, "lock_sha256": lock,
            "robot_model_sha256": model, "seal_commit": seal.commit if seal else None,
            "conditions_sha256": seal.sha256 if seal else None}


# ---------------------------------------------------------------- the four commands, and what each is asked, in order

_LISTS = [(POLICY_LIST, records.POLICIES), (MODEL, records.MODEL)]
_SMALL = [(LOOK, records.LOOK), (FALLS, records.FALLS), (CHECKS, records.CHECKS)]


def _starts(record: str, *numbers: int) -> list:
    names = {1: ["start-1"], 2: list(SETUP), 3: ["start-3"]}
    return [(f"{record}/{name}.json", records.start_form(n)) for n in numbers for name in names[n]]


def image(here: Here, cloud) -> tuple[list[dict], bool]:
    """`go1 image`. Returns the ledger, and whether this lock file and this image file have their image already."""
    _runs_from_here(here)
    _can_be_written(here)
    lines = ledger.read(here.folder)
    _lock_file(here)
    here.bytes(IMAGE_FILE)                      # read before Modal's client loads it: the hash that is kept is of what it could build from
    _ledger_knows_the_volume(cloud, lines)
    if ledger.image_built(lines, here.sha(LOCK), here.sha(IMAGE_FILE)):
        return lines, True
    _fits_the_cap(lines, "the image sets", ledger.IMAGE)
    _every_app_stopped(cloud, START_WAITS)
    return lines, False


def start(here: Here, cloud, n: int) -> tuple[list[dict], conditions.Seal | None]:
    """One of our own three starts. Returns the ledger, and the sealed list that starts 2 and 3 run."""
    _can_be_written(here)
    _forms(here, _LISTS + (_SMALL if n == 1 else [(conditions.FILE, records.CONDITIONS)] + _starts("record", 1, 2, 3)))
    _policies(here)
    _runs_from_here(here)
    _whole_history(here)
    _code_committed(here)
    lines = ledger.read(here.folder)
    if n == 1:
        _nothing_that_decides_a_result_changed(here, lines)
        _code_is_public(here)
    _recorded_files(here)
    seal = None
    if n == 1:
        _start_1_is_not_over(here)
        _small_records(here)
        _none_of_the_49()
    else:
        seal = check_seal(here)
        if n == 3:
            _setup_check_passed(here, "record", seal)
    _ledger_knows_the_volume(cloud, lines)
    if n == 2:
        _setup_check_is_not_done(here, "record", seal.sha256)
    if n == 3:
        _start_3_is_not_done(here, "record")
    _started_once(lines, n)
    _has_its_image(here, lines)
    _fits_the_cap(lines, f"start {n} sets", n)
    _every_app_stopped(cloud, START_WAITS)
    return lines, seal


def own_start(here: Here, cloud, n: int, record: str) -> tuple[conditions.Seal, int]:
    """A start on a reader's own account, with its results in their own folder. Returns the sealed list and this try's number."""
    _can_be_written(here, record)
    _forms(here, _LISTS + [(conditions.FILE, records.CONDITIONS)] + _starts(record, *((1, 2, 3) if n > 1 else ())))
    _policies(here)
    _runs_from_here(here)
    _whole_history(here)
    _code_committed(here)
    _recorded_files(here)
    _results_are_public(here)
    if n == 1:
        seal = _is_the_sealed_list(here)
        _none_of_the_49()
    else:
        seal = check_seal(here, record)
        if n == 3:
            _setup_check_passed(here, record, seal)
    paths = _on_the_volume(cloud)
    if n == 2:
        _setup_check_is_not_done(here, record, seal.sha256)
    if n == 3:
        _start_3_is_not_done(here, record)
    done = [int(m[1]) for m in (re.fullmatch(rf"{re.escape(record)}-start-{n}-try-(\d+)", this) for this in _markers(paths)) if m]
    return seal, max(done, default=0) + 1


def seal(here: Here, cloud) -> dict:
    """`go1 seal`: everything starts 2 and 3 will ask of what is here, before a file is written that cannot be changed.

    Returns the hashes and the commit that the sealed file names."""
    _can_be_written(here)
    _forms(here, _LISTS + _SMALL + _starts("record", 1))
    _policies(here)
    _runs_from_here(here)
    _whole_history(here)
    _code_committed(here)
    lines = ledger.read(here.folder)
    _nothing_that_decides_a_result_changed(here, lines)
    _code_is_public(here)
    _recorded_files(here)
    _nothing_is_sealed(here)
    _small_records(here)
    start_1 = _start_1_passed(here, "record")
    _ledger_knows_the_volume(cloud, lines)
    _fits_its_time(start_1)
    _fits_the_cap(lines, "starts 2 and 3 set", 2, 3)
    return {"policies": {run: here.sha(file) for run, file in POLICIES.items()}, "code_commit": here.code_commit(),
            "code": here.code_sha256(), "lock": here.sha(LOCK), "robot_model": here.sha(MODEL),
            "start_1": here.sha("record/start-1.json"), "checks": here.sha(CHECKS), "policies_list": here.sha(POLICY_LIST),
            "look": here.sha(LOOK), "falls": here.sha(FALLS)}


def usage(here: Here, cloud, usd: str, again: int | None) -> list[dict]:
    """`go1 usage`: whether this figure of Modal's can be the right one, and whether the start may be tried once more. Returns the ledger."""
    _can_be_written(here)
    _forms(here, _starts("record", again) if again in (2, 3) else [])
    lines = ledger.read(here.folder)
    if again == 1:
        _start_1_is_not_over(here)
    markers = _ledger_knows_the_volume(cloud, lines)
    if again == 2:
        _setup_check_is_not_done(here, "record", here.sha(conditions.FILE))
    if again == 3:
        _start_3_is_not_done(here, "record")
    _every_app_stopped(cloud, FIGURE_WAITS)
    _figure_can_be_right(lines, markers, usd, again)
    return lines
