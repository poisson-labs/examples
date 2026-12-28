"""Throwaway repositories for the launcher's tests: a public one, a clone of it, and a stand-in for Modal.

A world is a folder that holds `public.git` (what stands for the public repository), `here` (a clone, with
this example's own code in `go1-two-policies/`) and `cloud` (the stand-in's state). Nothing leaves the
folder: git is told to take the public repository's address for `public.git`, and no other address is let
through. Every record put in a world is made up (made_up.py).

The steps of a run, each made once in a run of the tests and copied for the test that asks for it:

    code      the code is on the public main branch
    records   on a branch: the policies, the lock file, the robot model and the three small records
    image     the image is built
    start-1   start 1 has passed
    sealed    the sealed file is written, merged, and main is pulled
    setup     the setup check has passed and its result is merged
    start-3   start 3 has given its result
    end       the stored verdict is written and merged

Two more are written by hand, with no command of the launcher, for the tests of the reader alone:

    results   every record of a finished run, as the launcher leaves them: sealed, merged, start 3's result in the folder
    stored    the same, with the verdict stored
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import made_up

TESTS = Path(__file__).resolve().parent
FOLDER = TESTS.parent
NAME = "go1-two-policies"
ADDRESS = "https://github.com/poisson-labs/examples"
STEPS = ["code", "records", "image", "start-1", "sealed", "setup", "start-3", "end"]
COPIED = ("src", "pyproject.toml", "requirements-gpu.in", "august-packages.txt", ".gitignore", "NOTICE", "README.md")
ELSEWHERE = {"TZ": "Pacific/Auckland", "LANG": "tr_TR.UTF-8", "LC_ALL": "tr_TR.UTF-8", "PYTHONHASHSEED": "4242"}


def refusal(words: str) -> str:
    """What a refused command prints, with every run of blanks and line ends read as one blank."""
    return f"Refused: {words} Nothing was started and nothing was spent."


class Result:
    def __init__(self, done: subprocess.CompletedProcess):
        self.code, self.out, self.err = done.returncode, done.stdout, done.stderr
        self.said = " ".join((done.stdout + "\n" + done.stderr).split())
        self.lines = [x for x in done.stdout.splitlines()]

    def __repr__(self):
        return f"exit {self.code}\n{self.out}\n{self.err}"


class World:
    def __init__(self, root: Path, more_env: dict | None = None):
        self.root = Path(root)
        self.pub, self.here, self.cloud = self.root / "public.git", self.root / "here", self.root / "cloud"
        self.folder = self.here / NAME
        self.volume = self.cloud / "volume"
        self.more_env = dict(more_env or {})

    # ---- git and files
    def env(self) -> dict:
        config = [("commit.gpgsign", "false"), ("init.defaultBranch", "main"), ("advice.detachedHead", "false"),
                  (f"url.{self.pub}.insteadOf", ADDRESS + ".git"), (f"url.{self.pub}.insteadOf", ADDRESS)]
        e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        e.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file",
                  "GIT_AUTHOR_NAME": "A Made-up Name", "GIT_AUTHOR_EMAIL": "made-up@example.com",
                  "GIT_COMMITTER_NAME": "A Made-up Name", "GIT_COMMITTER_EMAIL": "made-up@example.com",
                  "GIT_AUTHOR_DATE": "2027-01-04T12:00:00Z", "GIT_COMMITTER_DATE": "2027-01-04T12:00:00Z",
                  "GIT_CONFIG_COUNT": str(len(config)), "PYTHONDONTWRITEBYTECODE": "1",
                  "HOME": str(self.root / "home"),                 # the launcher's one lock lies under the user's home: each world has its own
                  "PYTHONPATH": os.pathsep.join([str(self.folder / "src"), str(TESTS)])})
        for i, (k, v) in enumerate(config):
            e[f"GIT_CONFIG_KEY_{i}"], e[f"GIT_CONFIG_VALUE_{i}"] = k, v
        e.update(self.more_env)
        return e

    def git(self, *args, ok: bool = True, at: Path | None = None) -> str:
        done = subprocess.run(["git", "-C", str(at or self.here), *args], capture_output=True, text=True, env=self.env())
        if ok and done.returncode:
            raise RuntimeError(f"git {' '.join(args)}: {done.stderr}")
        return done.stdout.strip()

    def path(self, rel: str) -> Path:
        return self.folder / rel

    def put(self, rel: str, data: bytes | str):
        at = self.path(rel)
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_bytes(data if isinstance(data, bytes) else data.encode())

    def get(self, rel: str) -> bytes | None:
        return self.path(rel).read_bytes() if self.path(rel).is_file() else None

    def js(self, rel: str):
        data = self.get(rel)
        return None if data is None else json.loads(data)

    def remove(self, rel: str):
        self.path(rel).unlink()

    def commit(self, message: str = "a made-up commit"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def switch(self, branch: str, new: bool = False):
        self.git("switch", "-q", *(["-C", branch] if new else [branch]))

    def push(self):
        self.git("push", "-q", "origin", "main")

    def merge(self, branch: str, how: str = "merge"):
        """A pull request from `branch`, merged on the public repository; main is then pulled."""
        self.switch("main")
        if how == "merge":
            self.git("merge", "-q", "--no-ff", "-m", f"Merge {branch}", branch)
        elif how == "squash":
            self.git("merge", "-q", "--squash", branch)
            self.git("commit", "-q", "-m", f"{branch}, squashed")
        elif how == "rebase":
            self.git("rebase", "-q", "main", branch)
            self.switch("main")
            self.git("merge", "-q", "--ff-only", branch)
        else:
            raise ValueError(how)
        self.push()

    def merge_and_change(self, name: str, rel: str, data: bytes):
        """Main moves on, another branch is merged, and one file is rewritten inside the merge commit itself."""
        self.switch(f"other-{name}", new=True)
        self.put(f"notes-{name}.txt", "made-up\n")
        self.commit("another folder")
        self.switch("main")
        self.put(f"more-{name}.txt", "made-up\n")
        self.commit("main moves on")
        self.git("merge", "-q", "--no-ff", "--no-commit", f"other-{name}")
        self.put(rel, data)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "a merge, with a file rewritten inside it")
        self.push()

    def code_commit(self) -> str:
        """The last commit of the public main branch, along its own line, that changed a code file."""
        return self.git("log", "-1", "--first-parent", "--format=%H", "origin/main", "--", *(f"{NAME}/{root}" for root in made_up.CODE_ROOTS))

    def head(self) -> str:
        return self.git("rev-parse", "HEAD")

    def public(self, rel: str) -> bytes | None:
        done = subprocess.run(["git", "-C", str(self.pub), "show", f"main:{NAME}/{rel}"], capture_output=True)
        return None if done.returncode else done.stdout

    # ---- the ledger, the volume and the apps
    def ledger(self) -> list[dict]:
        return [json.loads(x) for x in (self.get("record/ledger.jsonl") or b"").decode().splitlines()]

    def sum(self) -> int:
        """The ledger's sum in ten-thousandths of a dollar: the last figure given, and every set-aside after it."""
        total = 0
        for one in self.ledger():
            if one["kind"] == "usage":
                total = made_up.cents(one["usd"])
            elif one["kind"] == "set-aside":
                total += made_up.cents(one["usd"])
        return total

    def on_volume(self) -> list[str]:
        return sorted(p.relative_to(self.volume).as_posix() for p in self.volume.rglob("*") if p.is_file()) if self.volume.exists() else []

    def calls(self) -> list[dict]:
        at = self.cloud / "calls.jsonl"
        return [json.loads(x) for x in at.read_text().splitlines()] if at.exists() else []

    def apps(self) -> dict:
        at = self.cloud / "apps.json"
        return json.loads(at.read_text()) if at.exists() else {}

    def stop_apps(self):
        """Modal has seen that the launcher is gone, and stopped its app."""
        (self.cloud / "apps.json").write_text(json.dumps({n: "stopped" for n in self.apps()}))

    # ---- commands
    def go1(self, *args, timeout: int = 900, **script) -> Result:
        self.cloud.mkdir(exist_ok=True)
        cmd = [sys.executable, str(TESTS / "drive.py"), str(self.cloud), json.dumps(script), "--", *map(str, args)]
        return Result(subprocess.run(cmd, cwd=self.folder, env=self.env(), capture_output=True, text=True, timeout=timeout))

    def kept(self) -> dict:
        """Every file of the folder but the code and the launcher's scratch folder, by its hash."""
        out = {}
        for at in sorted(self.folder.rglob("*")):
            rel = at.relative_to(self.folder).as_posix()
            if at.is_file() and not rel.startswith(("src/", ".tmp/")) and "__pycache__" not in rel:
                out[rel] = made_up.sha(at.read_bytes())
        return out

    def costly(self) -> list[dict]:
        """The calls that can cost: a build or a run."""
        return [c for c in self.calls() if c["call"] in ("build", "run")]

    def refuses(self, words: str, *args, **script) -> Result:
        """The command is refused in these words, exit 1, and it changed nothing and asked Modal for nothing that costs."""
        before = (self.kept(), self.costly(), self.on_volume())
        got = self.go1(*args, **script)
        assert got.code == 1, f"go1 {' '.join(map(str, args))} was expected to be refused:\n{got!r}"
        assert got.said == refusal(words), f"go1 {' '.join(map(str, args))}:\n{got!r}"
        assert (self.kept(), self.costly(), self.on_volume()) == before, "a refused command left something behind"
        return got

    def not_refused(self, *args, **script) -> Result:
        """The command passes every refusal: it gets as far as asking Modal to run, where the stand-in turns it away."""
        got = self.go1(*args, end="no modal", **script)
        assert got.code == 3 and "The start could not be launched" in got.out, f"go1 {' '.join(map(str, args))} was expected to pass its refusals:\n{got!r}"
        return got

    def hand_seal(self, **changes) -> None:
        """A sealed file written by hand from what is here, for histories `go1 seal` itself would refuse."""
        f = lambda rel: made_up.sha(self.get(rel) or b"")
        fields = dict(policies={"v0": f("policies/v0.f32"), "v1": f("policies/v1.f32")},
                      code_commit=self.code_commit(),
                      code=made_up.code_sha256(self.folder), lock=f("requirements-gpu.lock"), robot_model=f("robot-model.json"),
                      start_1=f("record/start-1.json"), checks=f("record/checks.json"), policies_list=f("policies/policies.json"),
                      look=f("record/look.json"), falls=f("record/falls.json"))
        fields.update(changes)
        self.put("conditions.json", made_up.text(made_up.sealed_file(**fields)))

    def ok(self, *args, **script) -> Result:
        """A command that must go through: exit 0."""
        got = self.go1(*args, **script)
        assert got.code == 0, f"go1 {' '.join(map(str, args))} was expected to go through:\n{got!r}"
        return got

    # ---- the steps of a run
    def hashes(self) -> dict:
        f = self.folder
        return {"code": made_up.code_sha256(f), "rule": made_up.sha(self.get("src/go1_two_policies/rule.py") or b"")}

    def small_records(self, **changes):
        """What `go1 look`, `go1 falls` and the tests' own run write, made up, for the code that is here."""
        h = self.hashes()
        commit = self.git("rev-parse", "origin/main")
        files = {"look": made_up.look_file(commit, h["rule"]), "falls": made_up.falls_file(commit, h["rule"]), "checks": made_up.checks_file(h["code"])}
        for name, value in files.items():
            self.put(f"record/{name}.json", made_up.text({**value, **changes.get(name, {})}))

    def records(self):
        self.put("policies/v0.f32", made_up.policy_bytes(0))
        self.put("policies/v1.f32", made_up.policy_bytes(1))
        self.put("policies/policies.json", made_up.text(made_up.policies_list(self.folder)))
        self.put("requirements-gpu.lock", made_up.lock_text())
        self.put("robot-model.json", made_up.text(made_up.robot_model()))
        self.small_records()

    def step(self, name: str, how: str = "merge"):
        if name == "code":
            self.root.mkdir(parents=True, exist_ok=True)
            self.git("init", "-q", "--bare", "-b", "main", str(self.pub), at=self.root)
            self.git("init", "-q", "-b", "main", str(self.here), at=self.root)
            self.git("remote", "add", "origin", str(self.pub))
            (self.here / ".gitignore").write_text("__pycache__/\n*.py[cod]\n.venv/\n.env\n")
            if not (FOLDER / "src" / "go1_two_policies").is_dir():
                raise RuntimeError("there is no code in src/go1_two_policies yet")
            for name_ in COPIED:
                src = FOLDER / name_
                if src.is_dir():
                    shutil.copytree(src, self.folder / name_, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                elif src.is_file():
                    self.folder.mkdir(parents=True, exist_ok=True)
                    shutil.copy(src, self.folder / name_)
            self.commit("the code")
            self.push()
        elif name == "records":
            self.switch("run", new=True)
            self.records()
            self.commit("policies, lock file, robot model and the small records")
        elif name == "image":
            self.ok("image")
            self.commit("ledger")
        elif name == "start-1":
            self.ok("start", 1)
            self.commit("start 1")
        elif name == "sealed":
            self.ok("seal")
            self.commit("the sealed file")
            self.merge("run", how)
        elif name == "setup":
            self.ok("start", 2)
            self.switch("setup", new=True)
            self.commit("the setup check")
            self.merge("setup", how)
        elif name == "start-3":
            self.ok("start", 3)
        elif name == "end":
            self.ok("verdict", "--write")
            self.switch("results", new=True)
            self.commit("results")
            self.merge("results", how)
        else:
            raise ValueError(name)

    def results_by_hand(self, change=None, counts: dict | None = None, sealed: bool = True) -> "World":
        """From the code alone: every record of a finished run, written here as the launcher leaves them.

        `change(world)` may alter the small records and start 1's result before the list is sealed. With
        `sealed=False` no commit ever holds the sealed file, and the results name a seal that is nowhere: a
        history no real run can leave, for the one refusal that only such a history meets."""
        import stand_in

        self.switch("run", new=True)
        self.records()
        f = lambda rel: made_up.sha(self.get(rel) or b"")
        hashes = {"code": made_up.code_sha256(self.folder), "settled": f("src/go1_two_policies/settled.py"), "v0": f("policies/v0.f32"),
                  "v1": f("policies/v1.f32"), "lock": f("requirements-gpu.lock"), "robot_model": f("robot-model.json")}

        def record(n: int, **more) -> dict:
            return made_up.start_record(n, f"start-{n}-try-1", hashes=hashes, started_at=stand_in.STARTED_AT[n], ended_at=stand_in.ENDED_AT[n],
                                        code_commit=self.code_commit(), **more)

        self.put("record/start-1.json", made_up.text({**record(1), "result": made_up.start_1_result(), "rollouts_file": None, "rollouts_sha256": None}))
        if change:
            change(self)
        self.commit("the records up to start 1")
        self.hand_seal()
        seal = made_up.sha(self.get("conditions.json"))
        if sealed:
            self.commit("the sealed file")
            self.merge("run")
            seal_commit = self.git("log", "--full-history", "--no-merges", "--diff-filter=A", "--format=%H", "origin/main", "--", f"{NAME}/conditions.json")
        else:
            self.remove("conditions.json")
            self.merge("run")
            seal_commit = "0" * 40
        results = {2: made_up.setup_result(), 3: {"rollouts": 98_000, "breakdowns": 0}}
        lines = {2: made_up.start_2_lines(made_up.start_2_counts()), 3: made_up.start_3_lines(made_up.start_3_counts(counts))}
        for n in (2, 3):
            text = made_up.rollouts_text(lines[n])
            files = made_up.batch_files(n, lines[n], f"start-{n}-try-1", seal)
            whole = record(n, seal_commit=seal_commit, conditions_sha256=seal, batches=made_up.batch_entries(files, f"start-{n}-try-1"))
            self.put(f"record/start-{n}-rollouts.csv.gz", made_up.gz(text))
            self.put(f"record/start-{n}.json", made_up.text({**whole, "rollouts_file": f"start-{n}-rollouts.csv.gz",
                                                             "rollouts_sha256": made_up.sha(text), "result": results[n]}))
        return self

    def upto(self, name: str, how: str = "merge") -> "World":
        for one in STEPS[:STEPS.index(name) + 1]:
            self.step(one, how)
        return self

    def copy(self, to: Path, more_env: dict | None = None) -> "World":
        shutil.copytree(self.root, to, symlinks=True)
        w = World(to, more_env if more_env is not None else self.more_env)
        w.git("remote", "set-url", "origin", str(w.pub))
        return w

    def fix(self, rel: str = "src/go1_two_policies/simulator/runner.py", take: str = "main", records: bool = True):
        """A fix in one code file: its own pull request, merged, then taken into the run's branch."""
        self.commit("so far")
        self.switch("main")
        self.switch("fix", new=True)
        self.put(rel, (self.get(rel) or b"") + b"\n# a made-up fix\n")
        self.commit("a fix")
        self.merge("fix")
        self.switch("run")
        self.git("merge", "-q", "-m", f"take in {take}", take)
        if records:
            self.small_records()
            self.commit("the small records, made again on the fixed code")


class Worlds:
    """Each step of a run, made once. `at(step, folder)` gives a copy to change."""

    def __init__(self, factory):
        self.factory, self.made = factory, {}

    def at(self, step: str, to: Path, how: str = "merge", more_env: dict | None = None) -> World:
        return self._made(step, how).copy(Path(to) / "world", more_env)

    def _made(self, step: str, how: str) -> World:
        key = (step, how)
        if key not in self.made and step in ("results", "stored"):
            w = self._made({"results": "code", "stored": "results"}[step], "merge").copy(self.factory.mktemp(step) / "world")
            if step == "results":
                w.results_by_hand()
            else:
                w.ok("verdict", "--write")
            self.made[key] = w
        if key not in self.made:
            i = STEPS.index(step)
            root = self.factory.mktemp(f"{step}-{how}") / "world"
            if i == 0:
                w = World(root)
            else:
                # A merge by squash differs from a merge commit only from the first pull request on.
                before_how = how if i > STEPS.index("sealed") else "merge"
                w = self._made(STEPS[i - 1], before_how).copy(root)
            w.step(step, how)
            self.made[key] = w
        return self.made[key]
