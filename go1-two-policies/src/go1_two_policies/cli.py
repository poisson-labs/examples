"""The command `go1`.

    go1 verdict [--write] [--record F]     read the recorded rollouts and say what they show ($0, no login)
    go1 look <folder>                      the one look at published tracks
    go1 falls <v0 folder> <v1 folder>      the rule against every published fall
    go1 convert <v0> <v1>                  the two policies as plain numbers
    go1 model                              the robot model's files and their hashes
    go1 image | start <n> | seal | usage   the run on Modal, and its ledger

Every command's code is loaded when the command is called and not before, so `go1 verdict` loads
nothing of the simulator or of Modal, and runs where neither is installed.

It exits 0 when done (and passed, where something is checked), 1 when refused, 2 for a wrong command
line, 3 when a start was stopped after it began, 4 when it finished and a check failed, 130 when
interrupted.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import re
import sys
import tempfile
from pathlib import Path

OWN_FOLDERS = ("record", "src", "tests", "policies")
ONE_AT_A_TIME = ("image", "start", "seal", "usage")     # the commands on Modal: one of them runs at a time


def _folder_name(name: str) -> str:
    """A folder for the results of a run of one's own, beside `record`: letters, digits and hyphens."""
    if name.lower() in OWN_FOLDERS:         # on a Mac, Record is the same folder as record
        raise argparse.ArgumentTypeError(f"{name!r} is one of this example's own folders. Take another name, such as mine")
    if not re.fullmatch(r"[A-Za-z0-9-]+", name):
        raise argparse.ArgumentTypeError(f"{name!r} is not a folder name of letters, digits and hyphens for results of your own")
    return name


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="go1", description="Two Go1 walking policies on conditions held out from training.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    record = {"type": _folder_name, "metavar": "FOLDER", "default": None}

    verdict = commands.add_parser("verdict", help="read the recorded rollouts and print what they show ($0, no login)")
    verdict.add_argument("--write", action="store_true", help="store the verdict in record/verdict.json")
    verdict.add_argument("--record", help="read the results of a run of your own, in this folder beside record/", **record)

    look = commands.add_parser("look", help="the failure rule on 32 published rollouts of one easy condition")
    look.add_argument("folder", help="the folder of the first policy's published tracks")
    falls = commands.add_parser("falls", help="the failure rule against every published fall")
    falls.add_argument("v0", help="the folder of the first policy's published tracks")
    falls.add_argument("v1", help="the folder of the second policy's")

    convert = commands.add_parser("convert", help="write the two policies as plain numbers")
    convert.add_argument("v0", help="the first policy's original checkpoint")
    convert.add_argument("v1", help="the second policy's")
    commands.add_parser("model", help="list the robot model's files with their hashes")

    commands.add_parser("image", help="build the container image on Modal")
    start = commands.add_parser("start", help="run one of the three starts on Modal")
    start.add_argument("n", type=int, choices=(1, 2, 3), help="1 the wiring checks, 2 the setup check, 3 the 49 conditions")
    start.add_argument("--record", help="a run of your own, on your own Modal account: keep its results in this folder", **record)
    commands.add_parser("seal", help="write conditions.json, the sealed list")
    usage = commands.add_parser("usage", help="enter what Modal says was spent so far")
    usage.add_argument("dollars", help="Modal's own figure, in dollars")
    usage.add_argument("words", help="what happened, and what changed")
    usage.add_argument("--again", type=int, choices=(1, 2, 3), default=None, metavar="N", help="allow one more try of start N")
    return parser


def main(argv=None, *, cloud=None) -> int:
    """Run one command. `cloud` stands in for Modal where a test hands one in."""
    args = _parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")        # a terminal that cannot show a character still gets the line
        except (AttributeError, ValueError):
            pass
    try:
        if args.command not in ONE_AT_A_TIME:
            return _COMMANDS[args.command](args, cloud)
        from . import ledger

        with contextlib.ExitStack() as held:
            try:
                held.enter_context(ledger.one_at_a_time())
            except ledger.Refused as refusal:
                print(f"Refused: {refusal}", "Nothing was started and nothing was spent.", sep="\n")
                return 1
            return _COMMANDS[args.command](args, cloud)         # the lock is held until the command's last word is printed
    except KeyboardInterrupt:
        return 130


def _refused(words) -> int:
    print(f"Refused: {words}")
    return 1


def _here() -> Path | None:
    """The example's folder, which is where the command is run from; None when it is run from somewhere else."""
    here = Path.cwd()
    return here if (here / "src" / "go1_two_policies").is_dir() else None


NOT_HERE = "this is not the example's folder. Run go1 from examples/go1-two-policies."


def _write(path: Path, text: str) -> None:
    """A file put in place whole, or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="ascii", newline="\n")
    os.replace(part, path)


# ---------------------------------------------------------------- the $0 command

def _verdict(args, cloud) -> int:
    from . import reading, records

    if args.write and args.record:
        print("go1 verdict: --write stores the published run's verdict, and takes no --record", file=sys.stderr)
        return 2
    folder = _here()
    if folder is None:
        return _refused(NOT_HERE)
    record = args.record or "record"
    try:
        held = reading.held_to_the_seal(folder, record)
        checks_ok = not reading.no_stored_pass(held["checks"], held["start_1"])
        twice = reading.setup_failed_twice(folder, record)
        store = Path(tempfile.mkdtemp(prefix="go1-")) / "store"
        facts = reading.read(store, held["sealed"]["conditions"], held["rollouts"], checks_ok=checks_ok, setup_twice=twice)
    except (reading.Refused, records.WrongForm) as refusal:
        return _refused(refusal)

    start_3 = held["start_3"]
    lines = reading.printed(facts, sha8=start_3["rollouts_sha256"][:8], commit7=start_3["seal_commit"][:7])
    mine = reading.stored(facts, start_3["rollouts_sha256"])
    ours = folder / "record" / "verdict.json"
    code = 0
    if args.write:
        _write(ours, records.text(mine))
    try:
        published = records.read(folder, "record/verdict.json", records.VERDICT) if ours.is_file() else None
    except records.WrongForm as refusal:
        return _refused(refusal)
    if args.record:         # a run of one's own is compared with the published one in words, not in counts
        said = [None, None, None] if published is None else [published[key]["word"] for key, _, _ in reading.READINGS]
        gain = False if published is None else published["called_a_gain"]
        lines.append("The published run said: " + "; ".join(word or "none" for word in said) + ".")
        code = 0 if (said, gain) == (reading.words(facts), facts["called_a_gain"]) else 4
    elif published is not None:
        same = published == mine
        lines.append(f"Same as the stored verdict: {'yes' if same else 'no'}.")
        code = 0 if same else 4
    last = f"The store is at {store}."
    if reading.reads_on(facts):
        last += f" Read it with: poisson-prove diff held-out-v0 held-out-v1 --event walked --store {store}"
    print("\n".join([*lines, last]))
    return code


# ---------------------------------------------------------------- the rule on the published tracks

def _small_record(folder: Path, name: str, value: dict) -> str | None:
    """Write one of the two small records, with the public code commit and the rule's hash. Returns a refusal, or None."""
    from . import look, records

    commit = look.code_commit(folder)
    if commit is None:
        return f"the public main branch could not be read from {look.ADDRESS}. This folder must be a clone of it, and the code must be on its main branch."
    _write(folder / "record" / name, records.text({**value, "code_commit": commit, "rule_sha256": look.rule_sha256()}))
    return None


def _look(args, cloud) -> int:
    from . import look, settled

    folder = _here()
    if folder is None:
        return _refused(NOT_HERE)
    if not (Path(args.folder) / settled.LOOK_FILE).is_file():
        return _refused(f"there is no {settled.LOOK_FILE} in the folder that was given.")
    count, of = look.walked(Path(args.folder))
    value = {"format": "go1-two-policies.look/1", "condition": settled.LOOK_CONDITION, "walked": count, "of": of}
    refusal = _small_record(folder, "look.json", value)
    if refusal:
        return _refused(refusal)
    print(f"Walked: {count} of {of} (at least {settled.LOOK_LEAST_WALKED} needed).")
    return 0 if count >= settled.LOOK_LEAST_WALKED else 4


def _falls(args, cloud) -> int:
    from . import look, settled

    folder = _here()
    if folder is None:
        return _refused(NOT_HERE)
    counted = {}
    for run in ("v0", "v1"):
        given = Path(getattr(args, run))
        if not any(given.glob("tracks-*.npz")):
            return _refused(f"there are no tracks in the folder that was given for {run}.")
        counted[run] = look.falls(given)
    found = all(counted[run]["published_not_by_rule"] == 0 for run in counted)
    totals = all(counted[run]["by_rule"] == settled.RULE_FALLS[run] for run in counted)
    value = {"format": "go1-two-policies.falls/1", **counted, "passed": found and totals}
    refusal = _small_record(folder, "falls.json", value)
    if refusal:
        return _refused(refusal)
    said = "Falls, published and by this rule: " + "; ".join(
        f"{run} {counted[run]['published']:,} and {counted[run]['by_rule']:,}" for run in counted) + "."
    if not found:
        missed = sum(counted[run]["published_not_by_rule"] for run in counted)
        said += f" Published falls that this rule does not find, or finds later: {missed:,}."
    elif not totals:
        said += f" The rule's totals were expected to be {settled.RULE_FALLS['v0']:,} and {settled.RULE_FALLS['v1']:,}."
    else:
        said += " Every published fall is found."
    print(said)
    return 0 if found and totals else 4


# ---------------------------------------------------------------- the run on Modal: loaded only when called

def _convert(args, cloud) -> int:
    from .simulator import convert

    return convert.main(args.v0, args.v1)


def _model(args, cloud) -> int:
    from . import launch

    return launch.model()


def _image(args, cloud) -> int:
    from . import launch

    return launch.image(cloud=cloud)


def _start(args, cloud) -> int:
    from . import launch

    return launch.start(args.n, record=args.record, cloud=cloud)


def _seal(args, cloud) -> int:
    from . import launch

    return launch.seal(cloud=cloud)


def _usage(args, cloud) -> int:
    from . import launch

    return launch.usage(args.dollars, args.words, again=args.again, cloud=cloud)


_COMMANDS = {"verdict": _verdict, "look": _look, "falls": _falls, "convert": _convert, "model": _model, "image": _image,
             "start": _start, "seal": _seal, "usage": _usage}

if __name__ == "__main__":
    sys.exit(main())
