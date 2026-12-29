"""The ledger of the run on Modal: what each start may cost, written down before it is started.

`record/ledger.jsonl` holds one JSON object a line. Lines are added and never changed. There are three kinds:

    set-aside   written before each thing that can cost: the most that Modal's own limits let it cost
    built       the image of one set-aside was built
    usage       Modal's own figure for everything before this line, and which start may be tried once more

The sum is the last `usage` figure and every set-aside after it. A set-aside stands in full however its
start ends, and no cost is worked out here from a clock. Money is counted in whole ten-thousandths of a
dollar, so a sum has no rounding in it.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re
import time
from pathlib import Path

from . import records, settled

FILE = "record/ledger.jsonl"
APP = "go1-two-policies-"           # every app of this example is named this and then its start's id
IMAGE = 0                           # the image build stands in the ledger as start 0
LOCK = ".go1-two-policies/lock"     # under the user's home folder, so every clone on this computer meets the same one
ONE_AT_A_TIME = ("another go1 command of yours is still running on this computer. One runs at a time: wait for it to end, "
                 "then run this again.")


class Refused(ValueError):
    """A command that will not go on. `str()` gives the words that follow `Refused: `."""


# ---------------------------------------------------------------- one command at a time

@contextlib.contextmanager
def one_at_a_time():
    """Held by `go1 image`, `start`, `seal` and `usage` from before their first question to their last word.

    One lock for this user on this computer, whatever folder the command runs in. A command that finds it taken is
    refused at once and does not wait. The system frees it when its holder ends, however that happens. Two computers
    are not held apart by it."""
    try:
        import fcntl
    except ImportError:
        raise Refused("this system has no file lock to hold two commands apart. Run this on Linux or on a Mac.") from None
    try:
        at = Path.home() / LOCK
        at.parent.mkdir(parents=True, exist_ok=True)
        file = open(at, "ab")
    except (OSError, RuntimeError) as e:
        raise Refused(f"the lock that holds two commands apart could not be opened in your home folder ({type(e).__name__}).") from None
    with file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused(ONE_AT_A_TIME) from None
        yield


# ---------------------------------------------------------------- money

def units(usd: str) -> int:
    """Dollars as they are written, with four decimals, in whole ten-thousandths."""
    whole, _, part = usd.partition(".")
    return int(whole) * 10_000 + int(part)


def dollars(count: int) -> str:
    return f"{count // 10_000}.{count % 10_000:04d}"


CAP = units(settled.CAP_USD)


def set_aside_units(start: int) -> int:
    """What a start sets aside: the seconds that Modal's limits let it run, at the price of a second, rounded up."""
    if start == IMAGE:
        return units(settled.IMAGE_SET_ASIDE_USD)
    exact = settled.SET_ASIDE_S[start] * settled.USD_PER_SECOND * settled.ALLOWANCE * 10_000
    return math.ceil(round(exact, 6))           # rounded first, so that the last bit of a float cannot add a ten-thousandth


# ---------------------------------------------------------------- the lines

def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def start_id(start: int, k: int) -> str:
    return f"image-try-{k}" if start == IMAGE else f"start-{start}-try-{k}"


_USD = re.compile(r"(0|[1-9]\d*)\.\d{4}")
_ORNULL = records.Null(records.SHA)
_ASIDE = {"kind": records.Const("set-aside"), "written_at": records.Time, "start_id": str, "usd": str, "sum_after_usd": str,
          "start": records.OneOf(0, 1, 2, 3), "app_name": str, "limit_s": int, "set_aside_s": int, "code_sha256": _ORNULL,
          "frozen_sha256": _ORNULL, "lock_sha256": records.SHA, "image_sha256": records.SHA, "robot_model_sha256": _ORNULL,
          "policies_sha256": _ORNULL, "cap_usd": records.Const(settled.CAP_USD)}
_BUILT = {"kind": records.Const("built"), "written_at": records.Time, "start_id": str}
_USAGE = {"kind": records.Const("usage"), "written_at": records.Time, "usd": str, "sum_after_usd": str,
          "again": records.OneOf(None, 1, 2, 3), "words": str}
_FORMS = {"set-aside": _ASIDE, "built": _BUILT, "usage": _USAGE}
_OF_A_START = ("code_sha256", "frozen_sha256", "robot_model_sha256", "policies_sha256")     # null on an image's line


def _line(raw: str, before: list[dict]) -> dict:
    """One line, held to its form and to the lines before it. Raises ValueError when it is not right."""
    value = records.parse(raw, records.Either(*_FORMS.values()), FILE)
    if value["kind"] == "built":
        built = {x["start_id"] for x in before if x["kind"] == "built"}
        if value["start_id"] in built or value["start_id"] not in {x["start_id"] for x in tries(before, IMAGE)}:
            raise ValueError("a build with no image of its own before it")
        return value
    if not (_USD.fullmatch(value["usd"]) and _USD.fullmatch(value["sum_after_usd"])):
        raise ValueError("an amount that is not dollars with four decimals")
    if units(value["sum_after_usd"]) != total([*before, value]):
        raise ValueError("a sum that is not the sum")
    if value["kind"] == "usage":
        if not value["words"].strip():
            raise ValueError("a figure with no words")
        if units(value["usd"]) < units(figure(before)):
            raise ValueError("a figure below the one before it")
        return value
    start = value["start"]
    if value["start_id"] != start_id(start, len(tries(before, start)) + 1) or value["app_name"] != APP + value["start_id"]:
        raise ValueError("an id that does not count up")
    if any((value[name] is None) != (start == IMAGE) for name in _OF_A_START):
        raise ValueError("a hash that is missing, or that an image has no use for")
    if (value["usd"], value["limit_s"], value["set_aside_s"]) != (dollars(set_aside_units(start)), settled.LIMIT_S[start], settled.SET_ASIDE_S[start]):
        raise ValueError("an amount or a time that is not the one its start sets aside")
    return value


def _parse(text: str) -> list[dict]:
    lines: list[dict] = []
    for number, raw in enumerate(text.removesuffix("\n").split("\n") if text else [], start=1):
        try:
            lines.append(_line(raw, lines))
        except (ValueError, TypeError):
            raise Refused(f"the ledger is not whole: line {number}.") from None
    return lines


def read(folder: Path) -> list[dict]:
    """Every line of the ledger, each held to its form. A folder with no ledger has no lines. Raises Refused."""
    at = Path(folder) / FILE
    if not at.is_file():
        return []
    return _parse(at.read_bytes().decode("utf-8", errors="replace"))


def add(folder: Path, line: dict, judged: list[dict]) -> list[dict]:
    """Put one line at the end of the ledger, on disk before this returns. Returns the lines with it.

    `judged` is the ledger as this command read it and judged it. When another command has added a line since, in
    another window, nothing is written: what was judged is no longer what is there."""
    at = Path(folder) / FILE
    at.parent.mkdir(parents=True, exist_ok=True)
    with open(at, "ab+") as file:
        try:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX)
        except ImportError:         # a system without it has no such lock; the comparison below still stands
            pass
        file.seek(0)
        there = file.read().decode("utf-8", errors="replace")
        if _parse(there) != judged:
            raise Refused("the ledger changed while this command was checking it. Look at record/ledger.jsonl, then run the command again.")
        written = json.dumps(line, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n"
        after = _parse(there + ("\n" if there and not there.endswith("\n") else "") + written)
        file.write((written if not there or there.endswith("\n") else "\n" + written).encode())
        file.flush()
        os.fsync(file.fileno())
    return after


# ---------------------------------------------------------------- what the lines say

def total(lines: list[dict]) -> int:
    """The ledger's sum: the last figure of Modal's, and every set-aside written after it."""
    out = 0
    for x in lines:
        if x["kind"] == "usage":
            out = units(x["usd"])
        elif x["kind"] == "set-aside":
            out += units(x["usd"])
    return out


def tries(lines: list[dict], start: int) -> list[dict]:
    """The set-asides of one start, or of the image, in order."""
    return [x for x in lines if x["kind"] == "set-aside" and x["start"] == start]


def figure(lines: list[dict]) -> str:
    """The last figure of Modal's that was given; no dollars when none was."""
    given = [x["usd"] for x in lines if x["kind"] == "usage"]
    return given[-1] if given else dollars(0)


def since_the_figure(lines: list[dict]) -> list[dict]:
    """The lines written after the last figure of Modal's."""
    last = max((i for i, x in enumerate(lines) if x["kind"] == "usage"), default=-1)
    return lines[last + 1:]


def may_start(lines: list[dict], start: int) -> bool:
    """Each start is started once, and once more for each figure that allows it, written after its last try."""
    for x in reversed(lines):
        if x["kind"] == "set-aside" and x["start"] == start:
            return False
        if x["kind"] == "usage" and x["again"] == start:
            return True
    return True


def image_built(lines: list[dict], lock_sha256: str, image_sha256: str) -> bool:
    """Whether an image was built from this lock file and this image file."""
    built = {x["start_id"] for x in lines if x["kind"] == "built"}
    return any(x["start_id"] in built and (x["lock_sha256"], x["image_sha256"]) == (lock_sha256, image_sha256) for x in tries(lines, IMAGE))


def set_aside(lines: list[dict], start: int, hashes: dict) -> dict:
    """The line for the next try of a start, or of the image. `hashes` are those of the files that are here."""
    this = start_id(start, len(tries(lines, start)) + 1)
    amount = set_aside_units(start)
    return {"kind": "set-aside", "written_at": now(), "start_id": this, "usd": dollars(amount), "sum_after_usd": dollars(total(lines) + amount),
            "start": start, "app_name": APP + this, "limit_s": settled.LIMIT_S[start], "set_aside_s": settled.SET_ASIDE_S[start],
            "cap_usd": settled.CAP_USD, **{name: None for name in _OF_A_START}, **hashes}


def built(this: str) -> dict:
    return {"kind": "built", "written_at": now(), "start_id": this}


def usage(usd: str, words: str, again: int | None) -> dict:
    return {"kind": "usage", "written_at": now(), "usd": usd, "sum_after_usd": usd, "again": again, "words": words}


def stands(lines: list[dict]) -> str:
    return f"The ledger stands at ${dollars(total(lines))} of ${settled.CAP_USD}."
