"""The launcher: it builds the image, runs the three starts on Modal, seals the list, and keeps the ledger.

One way through, and each start once. A start sets aside in the ledger the most it can cost, runs in one
container, and is kept whole or not at all. A start that ends any other way than with its result leaves
nothing in the folder but its line in the ledger, and the launcher tries nothing again by itself.

The launcher reaches Modal through five calls and no others, so a test can stand in for it:

    read_volume()          every path on the example's volume
    build(app_name)        builds the image, in an app that runs nothing
    run(app_name, args)    runs one start to its end and returns what its container returned
    read_file(path)        one file of the volume
    list_apps()            the name and the state of each app

The second half of this file runs in the container. What the simulator does there comes from `machine`,
so that half can be run and tested where no simulator is.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import conditions, guards, ledger, records, settled
from .ledger import Refused

SCRATCH = ".tmp"
FINISHED, ALREADY = "finished", "already started"
STOPPED = "Stopped in the container: "
FAILED = "Failed in the container: "         # how the container hands on an error of its own, which its launcher may not be able to load
KEPT_NOTHING = "Nothing of this start is kept."


class NotLaunched(ConnectionError):
    """Modal did not start the container. `str()` is the error's last line."""


class Failed(RuntimeError):
    """The code failed in the container. `str()` is the error's last line."""


class Lost(RuntimeError):
    """Modal could not be reached any more while the container ran. `str()` is the error's last line."""


class NotKept(Exception):
    """A start whose container finished, and whose files are not right. `str()` is what is said of it."""


def _last_line(e: BaseException) -> str:
    """An error's last line, as Python prints it: its kind and what it says."""
    if isinstance(e, (NotLaunched, Failed, Lost)):
        return str(e)
    said = str(e).strip().splitlines()
    return f"{type(e).__name__}: {said[-1].strip()}" if said else type(e).__name__


def _say(*lines) -> None:
    for line in lines:
        print(line, flush=True)


def _refused(words) -> int:
    _say(f"Refused: {words}", "Nothing was started and nothing was spent.")
    return 1


def _here() -> guards.Here:
    from . import cli

    if cli._here() is None:
        raise Refused(cli.NOT_HERE)
    return guards.Here()


# ---------------------------------------------------------------- the commands

def model() -> int:
    """`go1 model`: the robot model's files with their hashes, as the simulator's own package fetches them."""
    from . import cli
    from .simulator import runner

    if cli._here() is None:
        _say(f"Refused: {cli.NOT_HERE}")
        return 1
    value = records.robot_model(runner.model_folders())
    cli._write(Path.cwd() / guards.MODEL, records.text(value))
    _say(f"Robot model: {len(value['files']):,} files, sha256 {value['sha256']}.")
    return 0


def image(*, cloud=None) -> int:
    """`go1 image`: the container's image, built once from this lock file and this image file."""
    cloud = cloud or OnModal(builds=True)
    try:
        here = _here()
        lines, there = guards.image(here, cloud)
        if there:
            _say("Image ready. It was already built from this lock file and this image file.")
            return 0
        line = ledger.set_aside(lines, ledger.IMAGE, {"lock_sha256": here.sha(guards.LOCK), "image_sha256": here.sha(guards.IMAGE_FILE)})
        lines = ledger.add(here.folder, line, lines)
    except Refused as refusal:
        return _refused(refusal)
    try:
        cloud.build(line["app_name"])
    except Exception as e:
        print(_last_line(e), file=sys.stderr)
        _say(f"The image was not built. Its ${line['usd']} stays set aside.")
        return 3
    now = guards.Here(here.folder)          # what the image was built from is what the line names: both files, read again
    changed = [file for file in (guards.LOCK, guards.IMAGE_FILE) if now.sha(file) != here.sha(file)]
    if changed:
        _say(f"The image was built, and {changed[0]} changed while it was built, so no line says an image was built from it. "
             f"Its ${line['usd']} stays set aside. Run: go1 image")
        return 3
    try:
        ledger.add(here.folder, ledger.built(line["start_id"]), lines)
    except Refused as refusal:              # the ledger is no longer the one this command wrote its line in
        _say(f"The image was built, and the ledger did not take its line: {refusal} Its ${line['usd']} stays set aside.")
        return 3
    _say("Image ready.")
    return 0


def seal(*, cloud=None) -> int:
    """`go1 seal`: the sealed list, written from what is here once everything starts 2 and 3 will ask of it holds."""
    from . import cli

    try:
        here = _here()
        raw = records.text(conditions.sealed_file(**guards.seal(here, cloud or OnModal())))
        try:
            conditions.Seal(raw.encode(), "0" * 40)     # it reads back, and every settled part of it is the settled one
        except ValueError as wrong:
            raise Refused(f"the sealed file could not be written right: {wrong}.") from None
    except Refused as refusal:
        return _refused(refusal)
    cli._write(here.folder / conditions.FILE, raw)
    _say(f"Sealed file written: {len(conditions.build())} conditions, sha256 {records.sha256(raw)}. "
         "It counts once it is on the public main branch.")
    return 0


def usage(dollars: str, words: str, *, again: int | None = None, cloud=None) -> int:
    """`go1 usage`: Modal's own figure for everything before now, and with `again` one more try of a start."""
    given = re.fullmatch(r"(\d+)(?:\.(\d{1,4}))?", dollars)
    if not given or not words.strip():
        wrong = "the dollars are a number with at most four decimals, such as 0.4512" if not given else "say what happened, and what changed"
        print(f"go1 usage: {wrong}", file=sys.stderr)
        return 2
    usd = f"{int(given[1])}.{(given[2] or '').ljust(4, '0')}"
    try:
        here = _here()
        lines = guards.usage(here, cloud or OnModal(), usd, again)
        lines = ledger.add(here.folder, ledger.usage(usd, words.strip(), again), lines)
    except Refused as refusal:
        return _refused(refusal)
    _say(f"Modal's figure, ${usd}, now stands for everything before this line. {ledger.stands(lines)}")
    if again:
        over = guards.over_the_cap(lines, again)
        _say(f"Start {again} does not fit yet: it sets aside {over}" if over else f"Start {again} may be started once more.")
    return 0


def start(n: int, *, record: str | None = None, cloud=None) -> int:
    """`go1 start <n>`: one of the three starts, from its refusals to its result in the folder of results."""
    cloud, own = cloud or OnModal(builds=True), record is not None
    record = record or "record"
    value = None
    try:
        here = _here()
        if own:
            sealed, k = guards.own_start(here, cloud, n, record)
            this, lines = f"{record}-{ledger.start_id(n, k)}", []
        else:
            lines, sealed = guards.start(here, cloud, n)
        if n == 2:
            _prove_is_here()
        if not own:
            line = ledger.set_aside(lines, n, guards.hashes_of_a_start(here))
            this = line["start_id"]
        args = guards.what_the_container_is_told(here, n, this, record, sealed)
        scratch = here.folder / SCRATCH / this            # this try's own: no other try's files are ever in it
        shutil.rmtree(here.folder / SCRATCH, ignore_errors=True)    # what a killed command left; no other command runs here now
        try:                                    # made before the start counts: one that could keep nothing would be paid for all the same
            if scratch.parent.is_symlink():
                raise OSError
            scratch.mkdir(parents=True)
        except OSError:
            raise Refused(f"the folder {SCRATCH}/, where a start makes its result ready, could not be made in this folder. Remove what "
                          "lies in its place, and run this again.") from None
        if not own:
            lines = ledger.add(here.folder, line, lines)        # from here on it counts, however it ends
    except Refused as refusal:
        return _refused(refusal)

    limit = settled.LIMIT_S[n]
    if own:
        _say(f"This runs on your own Modal account, and nothing here counts what it costs. Modal ends the work after {limit:,} s.")
        ends = KEPT_NOTHING
    else:
        begun = time.time()
        clock = lambda at: time.strftime("%H:%M:%S", time.localtime(at))
        _say(f"Start {n} sets aside ${line['usd']}. {ledger.stands(lines)}",
             f"Started at {clock(begun)}. Modal ends the work after {limit:,} s. If this command is still running at "
             f"{clock(begun + settled.SET_ASIDE_S[n])}, press Ctrl-C and look at: modal app list")
        ends = f"{KEPT_NOTHING} Its ${line['usd']} stays set aside. A second try is the owner's to allow: {guards.SECOND_TRY.format(n=n)}"

    try:
        try:
            _run(cloud, ledger.APP + this, args)
            value, rollouts = _fetched(cloud, args, sealed)
            _keep(scratch, here.folder / record, record, value, rollouts)
        except NotKept as wrong:
            _say(str(wrong), ends)
            return 3
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
            try:
                scratch.parent.rmdir()
            except OSError:
                pass
        _say(*_result_lines(value))
        if not own:
            _say(ledger.stands(lines))
    except KeyboardInterrupt:
        # Once the last file is in place the start is complete, whatever comes after. Before that, Ctrl-C gives it up.
        if value is None or not _in_place(here.folder / record, value):
            raise
        _say(f"Start {n} is complete: its result is in {record}/. Ctrl-C came after its last file was in place.")
        if not own:
            _say(ledger.stands(lines))
    return 0 if value["result"].get("passed", True) else 4


def _prove_is_here() -> None:
    """The setup check is read with Prove when the start is over. It is looked for before the start is paid for."""
    from importlib import metadata

    want = settled.PROVE["version"]
    try:
        found = metadata.version("poisson-prove")
    except metadata.PackageNotFoundError:
        found = None
    if found != want:
        raise Refused(f"the setup check is read with Prove {want}, and {'Prove ' + found if found else 'no Prove'} is installed here. "
                      "Run: pip install -e '.[start]'")


# ---------------------------------------------------------------- how a start ends, and what is kept of it

def _run(cloud, app_name: str, args: dict) -> None:
    """Run a start to its end. Returns when its container finished, and raises NotKept in every other case."""
    try:
        said = cloud.run(app_name, args)
    except TimeoutError:
        raise NotKept("The start reached its time limit.") from None
    except ConnectionError as e:
        raise NotKept(f"The start could not be launched: {_last_line(e)}") from None
    except Lost as e:
        raise NotKept(f"The launcher lost Modal while the container ran: {_last_line(e)}") from None
    except Exception as e:
        raise NotKept(f"The start failed in the container: {_last_line(e)}") from None
    if said == ALREADY:
        raise NotKept("Modal restarted this start, and the new container stopped itself.")
    if said != FINISHED:
        raise NotKept(said)


def batches(start: int) -> list[tuple[list[str], range]]:
    """Each batch of a start, in the order they run: the runs its rows belong to, and its rows' places in the list of the start's rows.

    A batch is up to 1,600 rows of one policy. In start 3 the two policies take turns."""
    if start == 1:
        from . import rows

        first = sum(1 for r in rows.start_1_rows() if r["run"] == "v0")
        return [(["v0"], range(first)), (["v1"], range(first, len(rows.start_1_rows())))]
    runs = [run for run, *_ in conditions.expected_rollouts(start)]
    blocks, at = [], 0
    for name in (("v0", "v1") if start == 3 else ("v0", "v1", "v0-")):          # the two twin runs of the setup check are one block
        size = sum(1 for run in runs if run == name or (name == "v0-" and run.startswith(name)))
        blocks.append([range(i, min(i + settled.BATCH_ROWS, at + size)) for i in range(at, at + size, settled.BATCH_ROWS)])
        at += size
    ordered = [one for pair in zip(*blocks) for one in pair] if start == 3 else [one for block in blocks for one in block]
    return [(list(dict.fromkeys(runs[i] for i in places)), places) for places in ordered]


_BATCH = {"number": int, "runs": records.ListOf(str), "rollouts": int, "rows_sha256": records.SHA, "tracks_sha256": records.SHA,
          "conditions_sha256": records.SHA, "start_id": str}


def _read(cloud, path: str) -> bytes:
    try:
        return cloud.read_file(path)
    except Exception:
        raise NotKept(f"{path} could not be fetched from the volume.") from None


def _fetched(cloud, args: dict, sealed) -> tuple[dict, str | None]:
    """What a finished start left on the volume: its record, whole and with its result, and its rollout file's text.

    Nothing is written here. Every batch is held to its own record and to the rows it must hold, and the rollout file
    to the one check the reader makes of it, before a result is worked out."""
    n, this = args["start"], args["start_id"]
    path = f"{this}/start.json"
    try:
        value = records.parse(_read(cloud, path), records.start_form(n, on_volume=True), path)
    except records.WrongForm as wrong:
        raise NotKept(str(wrong)) from None
    for field in ("start_id", "code_commit", "code_sha256", "settled_sha256", "policies", "lock_sha256", "robot_model_sha256", "seal_commit",
                  "conditions_sha256"):
        if value[field] != args[field]:
            raise NotKept(f"{path} is not the record of this start: {field}.")
    value.update(rollouts_file=None, rollouts_sha256=None)
    if n == 1:
        what = guards.start_1_not_whole(value)          # its result, its batches, its times and its machine, before anything is kept
        if what:
            raise NotKept(f"{path} is not the record of this start: {what}.")
        return value, None

    places = [tuple(str(x) for x in one[:4]) for one in conditions.expected_rollouts(n, args["attempt"])]
    planned, parts = batches(n), {}
    for number, (runs, at) in enumerate(planned):
        name = f"{this}/batch-{number:03d}"
        body, entry = _read(cloud, f"{name}.csv"), _read(cloud, f"{name}.json")
        lines = _whole(number, runs, [places[i] for i in at], body, entry, value, sealed.sha256)
        if lines is None:
            raise NotKept(f"Batch {number} on the volume is not whole.")
        parts[at.start] = lines
    if len(value["batches"]) != len(planned):
        raise NotKept(f"{path} is not the record of this start: batches.")

    text = records.rollouts_text(line for at in sorted(parts) for line in parts[at])        # by run, whatever order the batches ran in
    sha = records.sha256(text)
    try:
        rollouts = records.check_rollouts(text, start=n, attempt=args["attempt"], sha256=sha)
    except ValueError as wrong:
        raise NotKept(f"The rollout file did not pass its check: {str(wrong).rstrip('.')}.") from None
    name = f"start-{n}" + ("-repeat" if args["attempt"] == "repeat" else "")
    value.update(rollouts_file=f"{name}-rollouts.csv.gz", rollouts_sha256=sha)
    try:
        value["result"] = _result(n, text, rollouts, args["attempt"])
    except Exception as e:
        raise NotKept(f"The start's result could not be worked out: {_last_line(e)}") from None
    return value, text


def _whole(number: int, runs: list[str], places: list[tuple], body: bytes, entry: bytes, value: dict, seal_sha256: str) -> list[str] | None:
    """The rows of one batch, when it is whole: its record is of this seal, this start and this batch, its rows are the ones
    its place gives, and its hashes are the ones the start's own record holds. None when anything of it is not so."""
    try:
        said = records.parse(entry, _BATCH, "a batch")
        lines = body.decode("ascii").split("\n")
    except (records.WrongForm, UnicodeDecodeError):
        return None
    of_this = {"number": number, "runs": runs, "rollouts": len(places), "rows_sha256": records.sha256(body), "tracks_sha256": said["tracks_sha256"]}
    if said != {**of_this, "conditions_sha256": seal_sha256, "start_id": value["start_id"]}:
        return None
    if number >= len(value["batches"]) or value["batches"][number] != of_this:
        return None
    if lines[0] != records.HEADER or lines[-1] != "" or [tuple(line.split(",")[:4]) for line in lines[1:-1]] != places:
        return None
    return lines[1:-1]


def _result(n: int, text: str, rollouts, attempt: str) -> dict:
    if n == 2:
        from . import setup_check

        return setup_check.result(text, attempt)
    from . import rule

    asked = {c["number"]: conditions.asked(c) for c in conditions.build()}
    return {"rollouts": len(rollouts), "breakdowns": sum(1 for r in rollouts if rule.outcome(r.m, asked[r.condition]) == "error")}


def _record_name(value: dict) -> str:
    """The name a start's record is kept under: `start-2-repeat` for the repeat of the setup check."""
    return value["rollouts_file"].removesuffix("-rollouts.csv.gz") if value["rollouts_file"] else f"start-{value['start']}"


def _in_place(into: Path, value: dict) -> bool:
    """Whether this start's record, the last file to be moved, is in the folder of results."""
    try:
        return (into / f"{_record_name(value)}.json").read_bytes() == records.text(value).encode()
    except OSError:
        return False


def _keep(scratch: Path, into: Path, record: str, value: dict, rollouts: str | None) -> None:
    """Put a result in place whole or not at all: written in this try's own folder, then moved in, the rollout file first and the record last."""
    files = {f"{_record_name(value)}.json": records.text(value).encode()}
    if rollouts is not None:
        files = {value["rollouts_file"]: records.gz(rollouts), **files}
    try:
        into.mkdir(exist_ok=True)
        for file, data in files.items():
            with open(scratch / file, "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        for file in files:
            os.replace(scratch / file, into / file)
    except OSError as e:
        raise NotKept(f"The result could not be written into {record}/: {_last_line(e)}") from None


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _result_lines(value: dict) -> list[str]:
    """What a start prints of its result."""
    n, result = value["start"], value["result"]
    if n == 1:
        need = {k: f"{guards.seconds_needed(value, k):,}" for k in (2, 3)}
        return [f"{'check':23s}{'passes':9s}its plant fails",
                *(f"{c['name']:23s}{_yes(c['passed']):9s}{_yes(c['plant_failed'])}" for c in result["checks"]),
                f"The first policy walked in {result['rule_walked']} of {result['rule_of']} (at least {settled.PASS_MARKS['rule_least_walked']} needed).",
                f"At this speed start 2 needs about {need[2]} s of its {settled.LIMIT_S[2]:,}, and start 3 about {need[3]} s of its "
                f"{settled.LIMIT_S[3]:,}.",
                "Start 1 passed." if result["passed"] else "Start 1 did not pass."]
    if n == 3:
        return [f"{result['rollouts']:,} rollouts saved in {len(value['batches'])} batches."]
    one, two, three = result["part_1"], result["part_2"], result["part_3"]
    level = settled.SETUP_ONE_CONDITION_LEVEL / settled.SETUP_ONE_CONDITION_TESTS
    apart = [f"floor {c['friction']:g}, push {c['push_percent']}%" for c in two["conditions"] if min(c["v0_p"], c["v1_p"]) < level]
    outside = lambda part: "" if part["passed"] else " This part did not pass."
    say = [f"Falls on the twelve published conditions: the first policy {one['v0_falls']} (between {settled.SETUP_V0_BAND[0]} and "
           f"{settled.SETUP_V0_BAND[1]} needed), the second {one['v1_falls']} (between {settled.SETUP_V1_BAND[0]} and "
           f"{settled.SETUP_V1_BAND[1]} needed).{outside(one)}",
           "Each condition against its 32 published rollouts: " + ("no more apart than chance allows." if two["passed"] else
                                                                   "further apart than chance allows on " + "; ".join(apart) + ".") + outside(two),
           "The first policy against itself, on new rollouts: " + (f"{three['word']}." if three["word"] else "nobody walked, so there is no word.")
           + outside(three)]
    if result["breakdowns"]:
        say.append(f"Rollouts in which physics broke down: {result['breakdowns']:,}.")
    return [*say, "Setup check: passed." if result["passed"] else "Setup check: did not pass."]


# ---------------------------------------------------------------- Modal itself

class OnModal:
    """The five calls, made to Modal. Nothing here is loaded or asked before a command calls it.

    `builds` is given by a command that can make Modal build or start something. Such a command is refused, at its first
    call and so before its line in the ledger, while Modal's client is set to build images again."""

    def __init__(self, *, builds: bool = False):
        self.builds = builds

    def _app(self):
        from importlib import util

        if util.find_spec("modal") is None:
            raise Refused("modal is not installed here. Run: pip install -e '.[start]'")
        from .simulator import app

        names = app.set_to_build_again() if self.builds else []
        if names:
            raise Refused(f"Modal's client is set to build images again, or another way ({', '.join(names)}). A build that the ledger "
                          "does not hold could then run with this command. Unset it, and run this again.")
        return app

    def read_volume(self) -> list[str]:
        return self._app().paths_on_the_volume()

    def read_file(self, path: str) -> bytes:
        return self._app().file_on_the_volume(path)

    def build(self, app_name: str) -> None:
        self._app().build(app_name.removeprefix(ledger.APP))

    def run(self, app_name: str, args: dict) -> str:
        try:
            said = self._app().run(app_name.removeprefix(ledger.APP), args)
        except self._app().NotUp as e:
            raise NotLaunched(str(e)) from None
        if said.startswith(FAILED):
            raise Failed(said.removeprefix(FAILED))
        return said

    def list_apps(self) -> list[dict]:
        self._app()
        done = subprocess.run([sys.executable, "-m", "modal", "app", "list", "--json"], capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError("the list of apps could not be read")
        return [{"name": app["description"], "state": app["state"]} for app in json.loads(done.stdout)]      # Modal lists an app's name as its description


# ================================================================ in the container

def _now() -> str:
    return ledger.now()


def container(args: dict, *, folder: Path, volume: Path, commit, machine, log) -> str:
    """The whole of a start, in its container. Returns `finished`, `already started`, or the words of a stop.

    `folder` holds the example's files as the launcher had them, `volume` is the example's volume and `commit` saves it.
    `machine` is the simulator and the image around it. An error of the code is raised."""
    begun, started_at = time.monotonic(), _now()
    n, this = args["start"], args["start_id"]
    folder, volume = Path(folder), Path(volume)

    # The first act: a marker. A container that Modal starts again finds it, and does no work.
    marker = volume / "markers" / f"{this}.json"
    if marker.exists():
        return ALREADY
    _put(marker, records.text({"container_started_at": started_at, "start_id": this}).encode())
    commit()
    log(f"{this}: the marker is saved.")

    # What it was given is what the launcher saw, before a policy is loaded.
    differs = _differs(args, folder, machine)
    if differs:
        return f"{STOPPED}{differs} differs."
    from . import policy_file, rows

    if n == 1:
        listed = rows.start_1_rows()
        number = rows.one_of_the_49(listed)
        if number is not None:
            return f"{STOPPED}start 1 holds condition {number}, which is one of the new ones."
    else:
        given = folder / conditions.FILE
        raw = given.read_bytes() if given.is_file() else b""
        try:
            sealed = guards.public_seal(raw, args["seal_commit"])
        except ConnectionError:
            return f"{STOPPED}conditions.json could not be read from the public main branch."
        except ValueError as wrong:                     # the public list itself is not the settled one
            return f"{STOPPED}conditions.json is not a sealed list: {str(wrong).rstrip('.')}."
        if sealed is None or sealed.sha256 != args["conditions_sha256"]:
            return f"{STOPPED}conditions.json differs."
        listed = rows.sealed_rows(sealed, n, args["attempt"])
    log("The files are the recorded ones.")

    from . import wiring

    policies = {run: policy_file.read(folder / file) for run, file in guards.POLICIES.items()}
    named = {run: args["policies"][run]["sha256"] for run in policies}        # the recorded hash of each policy, as the launcher told it
    about = machine.info()
    if n == 1:
        acted = wiring.policies_as_recorded(policies, named, machine.act)
    planned = batches(1) if n == 1 else batches(n)
    seconds = {"load": round(time.monotonic() - begun, 3), "batches": [], "saves": []}
    log(f"Loaded in {seconds['load']:.1f} s. {len(planned)} batches to run.")

    entries, recorded = [], []
    for number, (runs, places) in enumerate(planned):
        real = [listed[i] for i in places]
        policy = policies["v0" if runs[0].startswith("v0") else "v1"]
        handed = wiring.as_handed(policy, real, policies, named)         # at the hand-over: these arrays, for these rows
        if n == 1:
            acted = {name: acted[name] and handed[name] for name in ("passed", "plant_failed")}
        elif not handed["passed"]:
            return f"{STOPPED}batch {number} was handed arrays that are not the recorded policy {handed['run']}."
        since = time.monotonic()
        out = machine.run_batch(policy, _filled(real, about))
        seconds["batches"].append(round(time.monotonic() - since, 3))
        if int(out["most_contacts"]) > settled.MOST_CONTACTS:
            return f"{STOPPED}too many contacts in batch {number}."
        if machine.compile_count() > 1:
            return f"{STOPPED}run_batch was compiled twice."
        entry = {"number": number, "runs": runs, "rollouts": len(real), "rows_sha256": None, "tracks_sha256": None}
        if n == 1:
            recorded.append((real, out))
        else:
            since = time.monotonic()
            entry.update(_save(volume, args, number, runs, real, out, range(len(real))))
            commit()
            seconds["saves"].append(round(time.monotonic() - since, 3))
        entries.append(entry)
        log(f"Batch {number} ran in {seconds['batches'][-1]:.1f} s.")

    value = {
        "format": "go1-two-policies.start/1", "start": n, "start_id": this, "started_at": started_at, "ended_at": None,
        "code_commit": args["code_commit"], "code_sha256": args["code_sha256"],
        "settled_sha256": records.file_sha256(folder / "src/go1_two_policies/settled.py"), "seal_commit": args["seal_commit"],
        "conditions_sha256": args["conditions_sha256"], "policies": args["policies"], "lock_sha256": args["lock_sha256"],
        "robot_model_sha256": args["robot_model_sha256"], "machine": about, "seconds": seconds, "batches": entries,
    }
    if n == 1:
        # One save, timed: the rows no policy drives, repeated to a whole batch. It says nothing of either policy.
        real, out = recorded[0]
        held = [i for i, row in enumerate(real) if not row["acts"]]
        since = time.monotonic()
        _save(volume, args, 0, ["held"], real, out, [held[i % len(held)] for i in range(settled.BATCH_ROWS)])
        commit()
        seconds["saves"].append(round(time.monotonic() - since, 3))
        log(f"One batch was saved in {seconds['saves'][0]:.1f} s.")
        result = value["result"] = wiring.result(recorded[0], recorded[1], acted)
        for c in result["checks"]:
            log(f"{c['name']}: passes, {_yes(c['passed'])}; its plant fails, {_yes(c['plant_failed'])}.")
        log(f"The first policy walked in {result['rule_walked']} of {result['rule_of']}.")
        log("Start 1 passed." if result["passed"] else "Start 1 did not pass.")
    value["ended_at"] = _now()
    _put(volume / this / "start.json", records.text(value).encode())
    commit()
    log("The start's record is saved.")
    return FINISHED


def _put(at: Path, data: bytes) -> None:
    at.parent.mkdir(parents=True, exist_ok=True)
    at.write_bytes(data)


_LOCKED = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?==([^\s;\\]+)")


def locked(text: str) -> dict:
    """The packages of a lock file: every name, with its version."""
    found = (_LOCKED.match(line) for line in text.splitlines())
    return {re.sub(r"[-_.]+", "-", m[1]).lower(): m[2] for m in found if m}


def _differs(args: dict, folder: Path, machine) -> str | None:
    """The first thing in the container that is not what the launcher saw, or None."""
    from . import reading

    if records.code_sha256(folder) != args["code_sha256"] or reading._package_differs(folder):
        return "the code"
    lock = (folder / guards.LOCK).read_bytes() if (folder / guards.LOCK).is_file() else b""
    if records.sha256(lock) != args["lock_sha256"]:
        return "the lock file"
    there = {re.sub(r"[-_.]+", "-", name).lower(): version for name, version in machine.packages().items()}
    for name, version in locked(lock.decode("utf-8", errors="replace")).items():        # the bytes that were just compared
        if there.get(name) != version:
            return f"package {name}"
    if records.sha256(records.text(records.robot_model(machine.model_folders()))) != args["robot_model_sha256"]:
        return "the robot model"
    for run, file in guards.POLICIES.items():
        if records.file_sha256(folder / file) != args["policies"][run]["sha256"]:
            return f"policy {run}"
    return None


def _filled(real: list[dict], about: dict) -> dict:
    """What the program is handed for one batch: its rows, and after them enough held robots of no condition to make it whole."""
    import numpy as np

    from . import rows

    fill = settled.FILLER
    side = {**fill, "push_start_s": settled.PUSH_START_S, "cut_step": settled.NO_CUT_STEP}
    filler = {"group": None, "place": None, "run": None, "acts": False, "plant": False, "asked": fill, "applied": side}
    given = rows.inputs([*real, *[filler] * (settled.BATCH_ROWS - len(real))], about["mass_kg"], about["gravity_m_s2"])
    assert all(len(v) == settled.BATCH_ROWS for v in given.values()) and np.all(given["seeds"][len(real):] == fill["seed"])
    return given


def _save(volume: Path, args: dict, number: int, runs: list[str], real: list[dict], out: dict, places) -> dict:
    """Write one batch to the volume: its rollouts' lines, its tracks, and last its own record. Returns its two hashes.

    `places` are the places in the batch that are saved, in order: never one of the filler."""
    import numpy as np

    from . import rule

    places = list(places)
    lines = []
    roll, pitch, yaw = rule.angles(out["quaternion"])
    for i in places:
        row, at = real[i], out["position"][i]
        m = rule.measure(at[:, 0], at[:, 1], at[:, 2], roll[i], pitch[i], yaw[i], out["contacts"][i], out["finite"][i],
                         settled.MOTIONS[row["asked"]["motion"]])
        start = records.start_hash(out["start_qpos"][i], out["start_qvel"][i])
        lines.append(records.rollout_line(row["run"] if row["acts"] else runs[0], row["group"], row["place"], row["applied"]["seed"], start, m))
    body = records.rollouts_text(lines).encode()
    tracks = io.BytesIO()
    np.savez_compressed(tracks, **{name: np.asarray(a)[places] for name, a in out.items() if name != "most_contacts"})
    hashes = {"rows_sha256": records.sha256(body), "tracks_sha256": records.sha256(tracks.getvalue())}
    entry = {"number": number, "runs": runs, "rollouts": len(places), **hashes, "conditions_sha256": args["conditions_sha256"],
             "start_id": args["start_id"]}
    name = volume / args["start_id"] / f"batch-{number:03d}"
    _put(name.with_suffix(".csv"), body)
    _put(name.with_suffix(".npz"), tracks.getvalue())
    _put(name.with_suffix(".json"), records.text(entry).encode())
    return hashes
