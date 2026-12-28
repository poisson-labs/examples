"""Runs one `go1` command in a process of its own, as a person would, with the stand-in in place of Modal.

    python drive.py <folder of the stand-in's state> <script as JSON> -- <the command's own arguments>

It is run from the example's folder, with that folder's `src/` first on the import path. The script is
the stand-in's (stand_in.py), and may also ask for one of these:

  die: {"at": "move", "count": k}     the process is killed just before its k-th move of a result into place
  rows: [...]                         rows put among start 1's own, before the launcher looks at them
  prove: {...}                        Prove's answer changed before the reader sees it (see `_change`)
  manifest: "no accepted change"      the runs are written into Prove without the accepted change
  check: "<words>"                    the one check of a rollout file fails with these words, whoever asks it
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RESULT = re.compile(r"(start-\d(-repeat)?\.json|rollouts\.csv\.gz)$")


def _kill_at_move(count: int):
    moves, real = [0], os.replace

    def replace(src, dst, *a, **k):
        if RESULT.search(str(dst)):
            moves[0] += 1
            if moves[0] == count:
                os._exit(137)
        return real(src, dst, *a, **k)

    os.replace = replace


def _plant_rows(planted: list):
    from go1_two_policies import rows

    real = rows.start_1_rows
    rows.start_1_rows = lambda: list(real()) + planted


def _fail_check(words: str):
    from go1_two_policies import records

    def check_rollouts(*a, **k):
        raise ValueError(words)

    records.check_rollouts = check_rollouts


def _no_accepted_change():
    import dataclasses

    from poisson_prove.store import Store

    real = Store.create_run

    def create_run(self, manifest, *a, **k):
        return real(self, dataclasses.replace(manifest, environment={}), *a, **k)

    Store.create_run = create_run


def _is_diff(cmd) -> bool:
    return isinstance(cmd, (list, tuple)) and "diff" in cmd and "--json" in cmd and any("prove" in str(c) for c in cmd[:3])


def _fingerprint(cmd) -> str:
    """What a reading depends on: its arguments, and the bytes of the two runs it compares."""
    cmd = [str(c) for c in cmd]
    store = Path(cmd[cmd.index("--store") + 1])
    at = cmd.index("diff")
    h = hashlib.sha256(json.dumps([c for c in cmd[at:] if c != str(store)]).encode())
    for run in cmd[at + 1:at + 3]:
        manifest = json.loads((store / run / "manifest.json").read_text())
        manifest.pop("created_at", None)
        h.update(json.dumps(manifest, sort_keys=True).encode())
        for part in sorted((store / run / "episodes").glob("*")):
            h.update(part.read_bytes())
    return h.hexdigest()


def _change(doc: dict, how: dict) -> dict:
    """Changes to Prove's answer. Each stands for an answer the reader must not take as it is."""
    for key, value in how.get("set", {}).items():
        doc[key] = value
    event = next(iter(doc["by_event"].values()))
    cells = event["cells"]
    if how.get("reverse"):
        cells.reverse()
    for label, changes in how.get("cells", {}).items():
        for c in cells:
            if c["config"]["condition"].startswith(label):
                c.update(changes)
    for key, value in how.get("event", {}).items():
        event[key] = value
    if how.get("drop_cell"):
        event["cells"] = [c for c in cells if not c["config"]["condition"].startswith(how["drop_cell"])]
    return doc


def _watch_prove(how: dict | None, kept: str | None, state: Path | None = None):
    """Stands between the reader and the `poisson-prove` program. A reading of the same runs with the same
    arguments is answered from the first time it was made, so that one run of the tests reads each made-up record
    set once; `how` then changes the answer for one test."""
    real = subprocess.run

    def run(cmd, *a, **k):
        if not _is_diff(cmd):
            return real(cmd, *a, **k)
        hit = Path(kept) / (_fingerprint(cmd) + ".json") if kept else None
        if hit and hit.exists():
            saved = json.loads(hit.read_text())
            done = subprocess.CompletedProcess(cmd, saved["code"], saved["out"], saved["err"])
        else:
            k2 = {x: v for x, v in k.items() if x not in ("capture_output", "text", "stdout", "stderr", "check", "encoding", "universal_newlines")}
            done = real(cmd, *a, capture_output=True, text=True, **k2)
            if hit:
                hit.write_text(json.dumps({"code": done.returncode, "out": done.stdout, "err": done.stderr}))
        if how and done.returncode == 0:
            only = how.get("only")
            if only is None or (only in [str(c) for c in cmd] or f"{cmd[cmd.index('diff') + 1]}:{cmd[cmd.index('--event') + 1]}" == only):
                done.stdout = json.dumps(_change(json.loads(done.stdout), how))
        if state is not None:                                               # what the reader was handed, for a test to read beside what it printed
            with open(state / "readings.jsonl", "a") as f:
                f.write(json.dumps({"runs": [str(c) for c in cmd[cmd.index("diff") + 1:cmd.index("diff") + 3]],
                                    "event": str(cmd[cmd.index("--event") + 1]), "code": done.returncode, "out": done.stdout,
                                    "args": [str(c) for c in cmd]}) + "\n")
        if not (k.get("text") or k.get("universal_newlines") or k.get("encoding")):
            done.stdout, done.stderr = done.stdout.encode(), (done.stderr or "").encode()
        if k.get("check") and done.returncode:
            raise subprocess.CalledProcessError(done.returncode, cmd, done.stdout, done.stderr)
        return done

    subprocess.run = run


def _block(names: list[str]):
    """These packages cannot be imported: the command must do without them."""
    import importlib.abc

    class Blocked(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname.split(".")[0] in names:
                raise ImportError(f"{fullname} is not to be imported here")
            return None

    sys.meta_path.insert(0, Blocked())


def main() -> int:
    state, script = Path(sys.argv[1]), json.loads(sys.argv[2])
    argv = sys.argv[4:]
    import stand_in

    cloud = stand_in.Cloud(state, Path.cwd(), script)
    die = script.get("die") or {}
    if die.get("at") == "move":
        _kill_at_move(die["count"])
    if script.get("manifest") == "no accepted change":
        _no_accepted_change()
    if script.get("prove") or os.environ.get("GO1_TESTS_READINGS"):
        _watch_prove(script.get("prove"), os.environ.get("GO1_TESTS_READINGS"), state)
    if script.get("block"):
        _block(script["block"])
    if script.get("rows"):
        _plant_rows(script["rows"])
    if script.get("check"):
        _fail_check(script["check"])
    from go1_two_policies import cli

    try:
        code = cli.main(argv, cloud=cloud)
    except SystemExit as e:
        code = e.code
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    print(code, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
