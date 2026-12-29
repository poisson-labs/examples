"""Runs one `go1` command as drive.py does, and at one moment of it does something else: another command, a changed file, Ctrl-C.

    python meanwhile.py <folder of the stand-in's state> <script as JSON> <what to do as JSON> -- <the command's own arguments>

The script is drive.py's. What to do is `{"at": <moment>, "do": [<step>, ...]}`, done once. The moments:

  read_volume | build | run | list_apps     the stand-in is asked for it the first time, and has not answered yet
  fetch:<k>                                  the launcher asks for its k-th file of the volume
  move:<k>                                   just before the k-th move of a result into place
  moved:<k>                                  just after it

The steps:

  {"go1": [...], "script": {...}, "folder": <another clone's folder of the example>}
                                             another command, in a process of its own, run to its end
  {"copy": [from, to]} | {"remove": path}    a file of the example's folder changed
  {"append": [path, text]}                   text added at the end of a file of the example's folder
  {"volume": path, "set": {"a.b": value}}    fields of a JSON file on the volume changed
  {"list": folder}                           every file under a folder of the example's folder
  {"interrupt": true}                        Ctrl-C, at this moment
  {"lose": "<words>"}                        the network is lost while the container runs, as the launcher's own way to
                                             Modal tells it

What each `go1` and `list` step gave is added to `<state>/meanwhile.jsonl`. What every container was told is
added to `<state>/told.jsonl`, whatever else is asked.

The script may also hold `"swap": [[module, old, new], ...]`: a module of the package is loaded with one piece of its
text replaced, in this process only. That is how a mistake is planted in code that must stay as it is committed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def swap(module: str, old: str, new: str) -> None:
    """Load one module of the package with `old` replaced by `new`. `old` must be there once."""
    import importlib

    loaded = importlib.import_module(f"go1_two_policies.{module}")
    text = Path(loaded.__file__).read_text()
    if text.count(old) != 1:
        raise SystemExit(f"{module}: the text to replace is there {text.count(old)} times, and must be there once")
    exec(compile(text.replace(old, new), loaded.__file__, "exec"), loaded.__dict__)


def _note(state: Path, name: str, value: dict) -> None:
    with open(state / name, "a") as out:
        out.write(json.dumps(value) + "\n")


def _json_set(at: Path, changes: dict) -> None:
    value = json.loads(at.read_text())
    for key, new in changes.items():
        *path, last = key.split(".")
        inner = value
        for part in path:
            inner = inner[part]
        inner[last] = new
    at.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def _do(state: Path, steps: list) -> None:
    here = Path.cwd()
    for step in steps:
        if "go1" in step:
            folder = Path(step.get("folder") or here)
            env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(folder / "src"), str(TESTS)])}
            cmd = [sys.executable, str(TESTS / "drive.py"), str(state), json.dumps(step.get("script", {})), "--", *map(str, step["go1"])]
            done = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, text=True)
            _note(state, "meanwhile.jsonl", {"go1": step["go1"], "code": done.returncode, "out": done.stdout, "err": done.stderr,
                                             "said": " ".join((done.stdout + "\n" + done.stderr).split())})
        elif "copy" in step:
            (here / step["copy"][1]).write_bytes((here / step["copy"][0]).read_bytes())
        elif "remove" in step:
            (here / step["remove"]).unlink()
        elif "append" in step:
            with open(here / step["append"][0], "a") as out:
                out.write(step["append"][1])
        elif "volume" in step:
            _json_set(state / "volume" / step["volume"], step["set"])
        elif "list" in step:
            under = here / step["list"]
            _note(state, "meanwhile.jsonl", {"list": step["list"],
                                             "files": sorted(p.relative_to(here).as_posix() for p in under.rglob("*") if p.is_file())})
        elif "interrupt" in step:
            raise KeyboardInterrupt
        elif "lose" in step:
            from go1_two_policies import launch

            if hasattr(launch, "Lost"):
                raise launch.Lost("ConnectionError: " + step["lose"])
            # A launcher with no name for it gets what Modal's client raises: its own error of this name, which is not Python's.
            raise type("ConnectionError", (Exception,), {})(step["lose"])
        else:
            raise ValueError(step)


def _watch(state: Path, what: dict) -> None:
    import drive
    import stand_in

    at, steps = what.get("at", ""), what.get("do", [])
    name, _, count = at.partition(":")
    done, counted = [], [0]

    def once() -> None:
        if not done:
            done.append(1)
            _do(state, steps)

    real_run = stand_in.Cloud.run

    def run(self, app_name, args):
        _note(state, "told.jsonl", args)
        if name == "run" and not done and any("lose" in step for step in steps):
            # The container had begun: its app is up and its marker is there.
            self._log("run", app_name=app_name, start=args["start"], start_id=args["start_id"])
            self._set_app(app_name, "running")
            self._put(f"markers/{args['start_id']}.json", json.dumps({"start_id": args["start_id"]}))
        if name == "run":
            once()
        return real_run(self, app_name, args)

    stand_in.Cloud.run = run
    for call in ("read_volume", "build", "list_apps"):
        if name == call:
            real = getattr(stand_in.Cloud, call)

            def asked(self, *a, _real=real, **k):
                once()
                return _real(self, *a, **k)

            setattr(stand_in.Cloud, call, asked)
    if name == "fetch":
        real_read = stand_in.Cloud.read_file

        def read_file(self, path):
            counted[0] += 1
            if counted[0] == int(count):
                once()
            return real_read(self, path)

        stand_in.Cloud.read_file = read_file
    if name in ("move", "moved"):
        real_replace = os.replace

        def replace(src, dst, *a, **k):
            if not drive.RESULT.search(str(dst)):
                return real_replace(src, dst, *a, **k)
            counted[0] += 1
            if name == "move" and counted[0] == int(count):
                once()
            out = real_replace(src, dst, *a, **k)
            if name == "moved" and counted[0] == int(count):
                once()
            return out

        os.replace = replace


def noted(w, name: str = "meanwhile.jsonl") -> list[dict]:
    """What the steps gave so far in a world, or what its containers were told (`told.jsonl`)."""
    at = w.cloud / name
    return [json.loads(line) for line in at.read_text().splitlines()] if at.exists() else []


def go1(w, what: dict, *args, **script):
    """`w.go1(...)` with something else done at one moment of it. Returns the command's result, and what each step gave."""
    import world

    w.cloud.mkdir(exist_ok=True)
    before = len(noted(w))
    cmd = [sys.executable, str(TESTS / "meanwhile.py"), str(w.cloud), json.dumps(script), json.dumps(what), "--", *map(str, args)]
    got = world.Result(subprocess.run(cmd, cwd=w.folder, env=w.env(), capture_output=True, text=True, timeout=900))
    return got, noted(w)[before:]


def main() -> int:
    state, script, what = Path(sys.argv[1]), json.loads(sys.argv[2]), json.loads(sys.argv[3])
    for module, old, new in script.pop("swap", []):
        swap(module, old, new)
    _watch(state, what)
    import drive

    sys.argv = [sys.argv[0], str(state), json.dumps(script), *sys.argv[4:]]
    return drive.main()


if __name__ == "__main__":
    sys.exit(main())
