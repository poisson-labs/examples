"""A stand-in for Modal: a volume that is a folder, a list of apps that is a file, and starts that end as a test says.

The launcher is given this in place of its own way to Modal. It has the five calls the launcher makes and
no others. What a start leaves on the volume is made up (made_up.py), unless the test asks for the
package's own container to do the work, with a made-up machine in place of the simulator.

`script` says how the cloud behaves for one command:
  volume: "unreadable"          the volume cannot be read
  apps: "unreadable"            the list of apps cannot be read
  build: "fails"                the image does not build
  end: how a start ends         finished (default), limit, error, marker, differs, unread, holds, contacts, twice,
                                restart, no modal, ctrl-c, killed, killed before its marker (the launcher is gone
                                once its app is up, and no container has left a marker yet)
  left: nothing | half | all    what a start that ends without a result has left on the volume (default half)
  spoil: what is wrong with a finished start's files
  failed, plant_passed, walked  start 1's result;  speed: its measured seconds
  counts: changes to the made-up counts of start 2 or 3;  passes: false, a setup check that fails
  die: {"at": "fetch", "count": k}   the launcher is killed when it asks for its k-th file
  container: "own"              run the package's own container, on the made-up machine (machine.py);
  machine: {...}                its faults, and: given {path: text added}, public "unreadable", marker "there",
                                rows [...] put among start 1's own once the launcher has looked
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import made_up

STARTED_AT = {1: "2027-01-04T15:01:12Z", 2: "2027-01-05T10:01:12Z", 3: "2027-01-06T10:01:12Z"}
ENDED_AT = {1: "2027-01-04T15:07:40Z", 2: "2027-01-05T10:08:30Z", 3: "2027-01-06T10:21:02Z"}
STOPS = {
    "differs": "Stopped in the container: policy v1 differs.",
    "unread": "Stopped in the container: conditions.json could not be read from the public main branch.",
    "holds": "Stopped in the container: start 1 holds condition 27, which is one of the new ones.",
    "contacts": "Stopped in the container: too many contacts in batch 4.",
    "twice": "Stopped in the container: run_batch was compiled twice.",
}


class Killed(BaseException):
    """The launcher is gone. Raised only where a test could not end the process itself."""


class Cloud:
    def __init__(self, state: Path, folder: Path, script: dict | None = None):
        self.state, self.folder, self.script = Path(state), Path(folder), script or {}
        self.volume = self.state / "volume"
        self.volume.mkdir(parents=True, exist_ok=True)
        self.fetched = 0

    # ---- what a test reads afterwards
    def _log(self, call: str, **more):
        ledger = self.folder / "record" / "ledger.jsonl"
        lines = len(ledger.read_text().splitlines()) if ledger.exists() else 0
        with open(self.state / "calls.jsonl", "a") as f:
            f.write(json.dumps({"call": call, "ledger_lines": lines, **more}) + "\n")

    def _apps(self) -> dict:
        at = self.state / "apps.json"
        return json.loads(at.read_text()) if at.exists() else {}

    def _set_app(self, name: str, state: str):
        apps = self._apps()
        apps[name] = state
        (self.state / "apps.json").write_text(json.dumps(apps))

    def _put(self, path: str, data: bytes | str):
        at = self.volume / path
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_bytes(data if isinstance(data, bytes) else data.encode())

    # ---- the five calls
    def read_volume(self) -> list[str]:
        """Every path on the volume."""
        self._log("read_volume")
        if self.script.get("volume") == "unreadable":
            raise RuntimeError("the volume could not be read")
        return sorted(p.relative_to(self.volume).as_posix() for p in self.volume.rglob("*") if p.is_file())

    def build(self, app_name: str) -> None:
        """Builds the image in an app of this name, and lets the app end."""
        self._log("build", app_name=app_name)
        self._set_app(app_name, "stopped")
        if self.script.get("build") == "fails":
            raise RuntimeError("the image build failed")

    def list_apps(self) -> list[dict]:
        """Modal's own list: each app's name and state."""
        self._log("list_apps")
        if self.script.get("apps") == "unreadable":
            raise RuntimeError("the list of apps could not be read")
        return [{"name": n, "state": s} for n, s in sorted(self._apps().items())]

    def read_file(self, path: str) -> bytes:
        """One file of the volume."""
        self.fetched += 1
        self._log("read_file", path=path)
        die = self.script.get("die") or {}
        if die.get("at") == "fetch" and die.get("count") == self.fetched:
            os._exit(137)
        at = self.volume / path
        if not at.is_file():
            raise FileNotFoundError(path)
        return at.read_bytes()

    def run(self, app_name: str, args: dict) -> str:
        """Runs one start to its end. Returns what the container returned: "finished", "already started",
        or the words of a stop it made by itself. Raises TimeoutError at Modal's time limit, ConnectionError
        when it could not be launched, and whatever the code raised when it failed in the container."""
        start, start_id = args["start"], args["start_id"]
        self._log("run", app_name=app_name, start=start, start_id=start_id)
        end = self.script.get("end", "finished")
        if end == "no modal":
            raise ConnectionError("Modal could not be reached")
        self._set_app(app_name, "running")
        if end == "killed before its marker":
            os._exit(137)
        if self.script.get("container") == "own":
            return self._own_container(app_name, args)
        if end == "marker":
            self._set_app(app_name, "stopped")
            raise RuntimeError("the volume's commit did not go through")
        self._put(f"markers/{start_id}.json", made_up.text({"container_started_at": STARTED_AT[start], "start_id": start_id}))
        if end == "finished":
            self._leave(start, start_id, args, whole=True)
            self._spoil(start, start_id)
        else:
            left = self.script.get("left", "half")
            if left != "nothing":
                self._leave(start, start_id, args, whole=left == "all")
        if end == "ctrl-c":
            raise KeyboardInterrupt
        if end == "killed":
            os._exit(137)
        self._set_app(app_name, "stopped")
        if end == "limit":
            raise TimeoutError("the function reached its time limit")
        if end == "error":
            raise ValueError("made-up")
        if end == "restart":
            return "already started"
        return STOPS.get(end, "finished")

    # ---- what the container leaves on the volume
    def _git(self, *args) -> str:
        r = subprocess.run(["git", "-C", str(self.folder), *args], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""

    def _hashes(self) -> dict:
        f = self.folder
        read = lambda p: made_up.sha((f / p).read_bytes()) if (f / p).is_file() else made_up.sha(b"")
        return {"code": made_up.code_sha256(f), "settled": read("src/go1_two_policies/settled.py"), "v0": read("policies/v0.f32"),
                "v1": read("policies/v1.f32"), "lock": read("requirements-gpu.lock"), "robot_model": read("robot-model.json")}

    def _record(self, start: int, start_id: str, args: dict, **more) -> dict:
        prefix = self._git("rev-parse", "--show-prefix")
        tip = "FETCH_HEAD" if self._git("rev-parse", "-q", "--verify", "FETCH_HEAD") else "origin/main"
        code_commit = args.get("code_commit") or self._git("log", "-1", "--first-parent", "--format=%H", tip, "--", *made_up.CODE_ROOTS)
        seal_commit = None
        if start > 1:
            seal_commit = args.get("seal_commit") or self._git(
                "log", "--full-history", "--no-merges", "--diff-filter=A", "--format=%H", tip, "--", "conditions.json")
        del prefix
        return made_up.start_record(start, start_id, hashes=self._hashes(), started_at=STARTED_AT[start], ended_at=ENDED_AT[start],
                                    code_commit=code_commit, seal_commit=seal_commit, speed={**made_up.SPEED, **self.script.get("speed", {})},
                                    **more)

    def _leave(self, start: int, start_id: str, args: dict, whole: bool):
        if start == 1:
            # The one save: rows that no policy drives. Then, as the container's last act, the record with the result.
            self._put(f"{start_id}/batch-000.csv", made_up.rollouts_text([]))
            self._put(f"{start_id}/batch-000.json", made_up.text({"number": 0, "runs": ["held"], "rollouts": 1600, "start_id": start_id}))
            if whole:
                result = made_up.start_1_result(self.script.get("failed", ()), self.script.get("plant_passed", ()), self.script.get("walked", 197))
                self._put(f"{start_id}/start.json", made_up.text({**self._record(1, start_id, args), "result": result}))
            return
        seal = made_up.sha((self.folder / "conditions.json").read_bytes())
        changes = {int(k): v for k, v in self.script.get("counts", {}).items()}
        if start == 2:
            if self.script.get("passes") is False:
                changes = {s: {"v0": {"walked": 27, "fell": 5}} for s in range(12)} | changes
            attempt = args["attempt"]                   # the seeds are the ones the launcher asked for
            lines = made_up.start_2_lines(made_up.start_2_counts(changes), attempt)
        else:
            lines = made_up.start_3_lines(made_up.start_3_counts(changes))
        files = made_up.batch_files(start, lines, start_id, seal)
        names = sorted(files)
        if not whole:
            names = names[:2 * (made_up.BATCHES[start] // 2)]
        for path in names:
            self._put(path, files[path])
        if whole:
            record = self._record(start, start_id, args, conditions_sha256=seal, batches=made_up.batch_entries(files, start_id))
            self._put(f"{start_id}/start.json", made_up.text(record))

    def _spoil(self, start: int, start_id: str):
        """Something wrong with what a finished start left. Each is one thing the launcher must find."""
        what = self.script.get("spoil")
        if not what:
            return
        at = lambda n, ext: self.volume / f"{start_id}/batch-{n:03d}.{ext}"
        js = lambda n: json.loads(at(n, "json").read_text())
        if what == "no record":
            (self.volume / f"{start_id}/start.json").unlink()
        elif what == "wrong hash":                      # a batch's rows are not the rows its record names
            body = at(3, "csv").read_text()
            at(3, "csv").write_text(body.replace(",0.300000,", ",0.310000,", 1))
        elif what == "half a record":
            at(3, "json").write_text(at(3, "json").read_text()[:40])
        elif what == "another seal":
            at(3, "json").write_text(made_up.text({**js(3), "conditions_sha256": made_up.sha("another made-up seal")}))
        elif what == "another start":                   # a batch that came from another start's folder
            at(3, "json").write_text(made_up.text({**js(3), "start_id": start_id.rsplit("-", 1)[0] + "-9"}))
        elif what == "left out":
            at(3, "csv").unlink()
            at(3, "json").unlink()
        elif what == "swapped":                         # two batches in each other's place, files and all
            for ext in ("csv", "json"):
                a, b = at(2, ext).read_bytes(), at(4, ext).read_bytes()
                at(2, ext).write_bytes(b)
                at(4, ext).write_bytes(a)
        elif what in ("row missing", "row twice", "another seed", "a twin", "filler kept", "filler copy"):
            # Whole batches whose hashes agree, with one row wrong: only the check of the rollout file, or of
            # the batch's own rows, can find it.
            n = 5 if start == 3 else 12
            if what.startswith("filler"):               # a batch that is short of 1,600 rows, with one of its filler rows left in
                n = 60 if start == 3 else 0
            lines = at(n, "csv").read_text().splitlines()
            if what == "filler kept":
                cells = lines[-1].split(",")
                lines.append(",".join([cells[0], cells[1], str(int(cells[2]) + 1), "0", made_up.start_hash_of(0), *cells[5:]]))
            elif what == "filler copy":
                lines.append(lines[1])
            elif what == "row missing":
                del lines[7]
            elif what == "row twice":
                lines.insert(8, lines[7])
            else:
                cells = lines[7].split(",")
                cells[3 if what == "another seed" else 4] = str(int(cells[3]) + 1) if what == "another seed" else "0" * 16
                lines[7] = ",".join(cells)
            body = "\n".join(lines) + "\n"
            at(n, "csv").write_text(body)
            at(n, "json").write_text(made_up.text({**js(n), "rows_sha256": made_up.sha(body)}))
            record = json.loads((self.volume / f"{start_id}/start.json").read_text())
            record["batches"][n]["rows_sha256"] = made_up.sha(body)
            if what.startswith("filler"):
                at(n, "json").write_text(made_up.text({**js(n), "rollouts": len(lines) - 1}))
                record["batches"][n]["rollouts"] = len(lines) - 1
            self._put(f"{start_id}/start.json", made_up.text(record))
        else:
            raise ValueError(what)

    def _own_container(self, app_name: str, args: dict) -> str:
        """The package's own container does the start's work, on the made-up machine. Its log is kept."""
        import shutil
        import tempfile

        from go1_two_policies import launch

        import machine

        faults = dict(self.script.get("machine", {}))
        folder = self.folder
        given = faults.pop("given", None)
        if given:                                                           # the container is handed another file than the launcher saw
            folder = Path(tempfile.mkdtemp(prefix="go1-made-up-folder-")) / "folder"
            shutil.copytree(self.folder, folder, ignore=shutil.ignore_patterns(".tmp", "__pycache__"))
            for rel, more in given.items():
                (folder / rel).write_bytes((folder / rel).read_bytes() + more.encode())
        if faults.pop("public", None) == "unreadable":
            os.environ["GIT_ALLOW_PROTOCOL"] = "none"
        if faults.pop("marker", None) == "there":                           # Modal started the container again
            self._put(f"markers/{args['start_id']}.json", made_up.text({"container_started_at": STARTED_AT[args["start"]], "start_id": args["start_id"]}))
        log = open(self.state / "log.txt", "a")

        def commit():
            if self.script.get("end") == "marker":
                raise RuntimeError("the volume's commit did not go through")

        def say(*words):
            log.write(" ".join(str(x) for x in words) + "\n")
            log.flush()

        planted = faults.pop("rows", None)
        if planted:                                                         # rows only the container sees: the launcher has looked already
            from go1_two_policies import rows

            real = rows.start_1_rows
            rows.start_1_rows = lambda: list(real()) + planted
        self.machine = machine.Machine(folder, **faults)
        try:
            return launch.container(dict(args), folder=folder, volume=self.volume, commit=commit, machine=self.machine, log=say)
        finally:
            log.close()
            self._set_app(app_name, "stopped")
