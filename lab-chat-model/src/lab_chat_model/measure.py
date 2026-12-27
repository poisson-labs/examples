"""The measurement: what must pass before a question is asked, the runs, and the decision.

A run asks one question at a time and writes each row to the disk before it asks the next, so a run that is cut off
at any point goes on with the same command, and no row is lost or there twice. The first run is the count.
"""

from __future__ import annotations

import collections
import fcntl
import functools
import json
import os
import pathlib
import statistics
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from . import files, labchat, questions, settled
from .files import Refused, Stop

Doc = dict[str, Any]
HERE = pathlib.Path(__file__).resolve().parent
#: The folder the package lies in, with its lock file, its pin and its tests.
TOP = HERE.parent.parent
#: Set by the tests, which start `plants` themselves, so that `plants` does not start them again.
UNDER_TEST = "LAB_CHAT_MODEL_UNDER_TEST"

# ---- the pin


def _beside(name: str) -> pathlib.Path:
    """A file or folder that lies beside the package's source and is no part of the package."""
    path = TOP / name
    if not path.exists():
        raise Refused(f"{name} is not beside the package: install the folder in place, with -e")
    return path


def _code() -> str:
    """One hash over the package's own files."""
    return files.digest_tree(files.under(HERE))


def _differs(one: Mapping[str, str], two: Mapping[str, str]) -> str | None:
    return next((part for part in labchat.PARTS if one.get(part) != two.get(part)), None)


def _pinned() -> Doc:
    """The pin, once the installed lab is found to be the one it names."""
    pin, here = files.read_one(_beside("lab.json")) or {}, labchat.pins()
    part = _differs(pin["files"], here["files"]) or ("version" if pin["version"] != here["version"] else None)
    if part is not None:
        raise Refused(f"the installed lab is not the pinned one: {part} differs")
    return pin


def _tests(*which: str) -> bool:
    """Runs tests of this folder, printing what they print."""
    if not os.environ.get("LAB_TESTS"):
        raise Refused("LAB_TESTS is not set: it names a checkout of the lab's public repo at the installed version's tag")
    sys.stdout.flush()
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *(str(_beside(one)) for one in which)]
    return subprocess.run(command, cwd=TOP, env={**os.environ, UNDER_TEST: "1"}, check=False).returncode == 0


def pin(wheel: pathlib.Path) -> None:
    """Writes the pin of the installed lab: its version, its wheel's hash, and a hash of each part the request comes from."""
    digest, here = files.digest(wheel), labchat.pins()
    locked = _beside("requirements.lock").read_text(encoding="utf-8").replace("\\\n", " ").splitlines()
    mine = [one for one in locked if one.startswith(f"poisson-labs=={here['version']} ")]
    if not any(f"--hash=sha256:{digest}" in one.split() for one in mine):
        raise Refused(f"{wheel.name} is not the wheel of poisson-labs {here['version']} that requirements.lock names")
    with zipfile.ZipFile(wheel) as held:
        inside = [(name.removeprefix("poisson_labs/"), held.read(name)) for name in held.namelist() if name.startswith("poisson_labs/") and not name.endswith("/")]
    parts = {part: files.digest_tree((name, data) for name, data in inside if name == part or name.startswith(part + "/")) for part in labchat.PARTS}
    part = _differs(parts, here["files"])
    if part is not None:
        raise Refused(f"the installed lab did not come from {wheel.name}: {part} differs")
    if not _tests("tests/test_same_bytes.py"):
        raise Refused("what is sent is not what the lab's chat sends: the same-bytes test did not pass")
    files.write(TOP / "lab.json", files.line({**here, "wheel": digest}))
    print(f"lab.json names poisson-labs {here['version']}, wheel {digest}")


# ---- the plants: the tests, and four scripted routers whose scores were worked out by hand

_ROUTERS: dict[str, Callable[[Doc], str]] = {
    "always none": lambda question: labchat.reply_text("none"),
    "always the first command, bare": lambda question: labchat.reply_text(labchat.names(question["menu"])[0]),
    "the right command, a made-up argument": lambda question: labchat.reply_text(
        question["command"], [] if question["command"] == "none" else [settled.MADE_UP_ARGUMENT]),
    "the label itself": lambda question: labchat.reply_text(question["command"], question["args"]),
}


def _routed(asked: Sequence[Doc], router: Callable[[Doc], str]) -> dict[str, dict[str, int]]:
    """How a router scores on the set, by group. It answers inside the program: over the network thousands of
    questions in a few seconds use up the machine's ports, and the server looks stopped."""
    chat = labchat.Chat(labchat.standing(), {}, answer=router)
    count: dict[str, collections.Counter[str]] = {group: collections.Counter() for group in settled.GROUPS}
    for question in asked:
        count[question["group"]][labchat.outcome(question, chat.ask(question))] += 1
    return {group: dict(sorted(got.items())) for group, got in count.items()}


def plants(data: pathlib.Path) -> None:
    """Runs the tests and the four routers on the finished set, and writes down that they passed, on what."""
    asked, lab = questions.closed(data), _pinned()
    ran = UNDER_TEST not in os.environ
    passed = _tests("tests") if ran else True
    routers = {name: _routed(asked, router) for name, router in _ROUTERS.items()}
    wrong = [f"{name}, {group}" for name, got in routers.items() for group in settled.GROUPS if got[group] != settled.ROUTERS[name][group]]
    for name, got in routers.items():
        print(name)
        for group in settled.GROUPS:
            print(f"  {group}  " + ", ".join(f"{outcome} {count}" for outcome, count in got[group].items()))
    files.write(data / "made" / "plants.json", files.line({**_measured(data, lab), "passed": passed and not wrong, "routers": routers,
                                                           "schema": "lab-chat-model.plants/1", "tests": "run" if ran else "left out"}))
    if not passed:
        raise Refused("the tests did not pass")
    if wrong:
        raise Refused(f"a router does not score as worked out: {wrong[0]}")
    print("the plants passed" + ("" if ran else f"; the tests were left out, since {UNDER_TEST} is set"))


def _measured(data: pathlib.Path, lab: Doc) -> Doc:
    """What a result of the plants, or a run, holds for: this code, this lab and this set."""
    return {"code": _code(), "lab": lab, "set": files.digest(data / "made" / "set.jsonl")}


# ---- a run

NO_LINE = "old is not one whole line of the text the lab's chat sends"


def _changed_line(path: pathlib.Path) -> Doc:
    """A changed line of the lab's text, handed over as a file. `old` must be one whole line of it, there once."""
    docs = [doc for _, doc in files.handed(path)] if path.is_file() else []
    try:
        doc = docs[0] if len(docs) == 1 else json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict) or set(doc) != {"new", "old"} or not all(isinstance(one, str) for one in doc.values()):
        raise Refused(f"{path.name} is not a changed line: it holds new and old")
    if labchat.system(settled.MENUS[-1]).split("\n").count(doc["old"]) != 1:
        raise Refused(NO_LINE)
    return doc


def _ready(data: pathlib.Path, name: str, line: Doc | None) -> Doc:
    """What a run is started with, once nothing is in the way of its first question."""
    lab = _pinned()
    at, version, digest = labchat.server(os.environ)
    if version is None:
        raise Refused(f"no Ollama answers at {at}")
    if digest != labchat.DIGEST:
        raise Refused(f"{labchat.TAG} is {digest or 'not here'}, not {labchat.DIGEST}")
    if labchat.chosen(os.environ) != labchat.TAG:
        raise Refused(f"the chat would use {labchat.chosen(os.environ)}")
    questions.closed(data)
    measured = _measured(data, lab)
    held = files.read_one(data / "made" / "plants.json") or {}
    if held.get("passed") is not True or any(held.get(one) != measured[one] for one in measured) or (held.get("tests") != "run" and UNDER_TEST not in os.environ):
        raise Refused("the plants have not passed on this set, code and lab")
    thrown = files.digest(data / "made" / "thrown.jsonl") if name == "first" else None
    doc = {**measured, "line": line, "model": {"digest": digest, "tag": labchat.TAG}, "name": name, "ollama": version, "schema": "lab-chat-model.run/1", "thrown": thrown}
    started = files.read_one(data / "runs" / name / "run.json")
    if started is not None:
        for field in sorted({*doc, *started}):
            if doc.get(field, field) != started.get(field, field):
                raise Refused(f"this run was started with another {field}")
    return doc


def _whole_lines(path: pathlib.Path) -> tuple[list[Doc], int]:
    """A run's rows and how many bytes they take. A last line that was cut off is left out."""
    data = path.read_bytes() if path.is_file() else b""
    data = data[: data.rfind(b"\n") + 1]
    try:
        rows = [files.parsed(text + "\n", f"line {at} of {path.name}") for at, text in enumerate(data.decode("utf-8").split("\n")[:-1], 1)]
    except UnicodeDecodeError:
        raise Refused(f"{path.name} is not as the code wrote it") from None
    return rows, len(data)


def _done(rows: Sequence[Doc], ids: Sequence[str], file: str) -> None:
    """Refuses rows that are not the first of a run's questions, each once and in their order."""
    for at, row in enumerate(rows):
        if at >= len(ids) or row["id"] != ids[at]:
            raise Refused(f"{file} is not this run's: {row['id']}")


def _answers(environ: Mapping[str, str]) -> bool:
    """Whether the server still answers: looked at up to three times, some seconds apart."""
    for look in range(settled.LOOKS):
        if look:
            time.sleep(settled.LOOK_SECONDS)
        if labchat.server(environ)[1] is not None:
            return True
    return False


def _asked(chat: labchat.Chat, question: Doc, name: str) -> labchat.Reply:
    """One question's reply. A call that got none stands as it is when it was sent and the server is still there; one
    that was not sent is asked once more."""
    for _ in range(2):
        reply = chat.ask(question)
        if reply.text is not None or reply.cut:
            return reply
        if not _answers(os.environ):
            raise Stop(f"Ollama stopped answering at {name}. Start it and give the same command again.", 2)
        if reply.sent is not None:
            return reply
    raise Refused(f"the lab did not send {name}")


class _Asking:
    """The questions of one run, asked in order into its files."""

    def __init__(self, folder: pathlib.Path, chat: labchat.Chat, trial: int | None) -> None:
        self.folder, self.chat, self.trial, self.warm = folder, chat, trial, False
        self.took: list[int] = []
        # Held as long as this program runs, so that a second one started by mistake adds no rows to the same run.
        self.alone = open(folder / "run.json", "rb")
        try:
            fcntl.flock(self.alone, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("this run is going on in another program") from None

    def _warm_up(self, name: str) -> None:
        """A question that is in no set, so that the model is loaded before the first call that counts."""
        for _ in range(settled.LOOKS):
            reply = _asked(self.chat, {"last": None, "menu": settled.MENUS[0], "more": [], "question": "Is this the first question of a run?"}, name)
            if reply.text is not None or reply.cut:
                self.warm = True
                return
        raise Refused("the model gave no reply to the question that warms it up")

    def ask(self, asked: Sequence[Doc], key: str, file: str, left_after: int = 0) -> list[Doc]:
        """Asks what has no row yet. `left_after` is how many the run asks once these are done."""
        path = self.folder / file
        rows, size = _whole_lines(path)
        _done(rows, [question[key] for question in asked], file)
        if len(rows) == len(asked):
            return rows
        if not self.warm:
            self._warm_up(asked[len(rows)][key])
        with open(path, "ab") as handle:
            handle.truncate(size)
            for question in asked[len(rows) :]:
                reply = _asked(self.chat, question, question[key])
                row = {"args": list(reply.ran[1:]) if reply.ran else [], "command": reply.ran[0] if reply.ran else None, "cut": reply.cut, "id": question[key],
                       "ms": reply.ms, "outcome": labchat.outcome(question, reply), "reply": reply.text, "sent": reply.sent, "tokens": reply.tokens,
                       "trial": self.trial}
                handle.write(files.line(row).encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
                rows.append(row)
                self.took.append(reply.ms)
                if len(rows) % settled.SAY_EVERY == 0:
                    self._say(len(rows), len(asked), file, len(asked) - len(rows) + left_after)
        return rows

    def _say(self, done: int, of: int, file: str, left: int) -> None:
        """How far the run is. It says nothing of how the model does."""
        middle = statistics.median_low(self.took)
        print(f"{file}: {done} of {of} done; the middle call took {middle} ms; about {-(-middle * left // 60000)} min left", flush=True)


def _whole_run(data: pathlib.Path, asked: Sequence[Doc]) -> bool:
    """Whether the first run has a row for each of its questions, the thrown-out ones too."""
    folder = data / "runs" / "first"
    if not (folder / "run.json").is_file():
        return False
    rows, _ = _whole_lines(folder / "rows.jsonl")
    _done(rows, [question["id"] for question in asked], "rows.jsonl")
    lost = files.read_lines(data / "made" / "thrown.jsonl")
    return len(rows) == len(asked) and len(_whole_lines(folder / "thrown.jsonl")[0]) == len(lost)


def run(data: pathlib.Path, name: str, line_file: pathlib.Path | None = None) -> None:
    """Asks the model: `first`, `second`, or `line-<n>`, a trial of one changed line of the lab's text."""
    trial = int(name.removeprefix("line-")) if name.startswith("line-") else None
    if (trial is None) is not (line_file is None):
        raise Refused("a run named line-<n> takes a changed line with --line, and no other run does")
    line = None if line_file is None else _changed_line(line_file)
    doc = _ready(data, name, line)
    asked = questions.closed(data)
    if name != "first":
        if not _whole_run(data, asked):
            raise Refused("the first run is not whole")
        was = files.read_one(data / "runs" / "first" / "run.json")
        other = next((field for field in ("lab", "model", "set") if was[field] != doc[field]), None)
        if other is not None:
            raise Refused(f"the first run was started with another {other}")
    folder = data / "runs" / name
    misses = [] if trial is None else _missed(data, asked)
    if not (folder / "run.json").exists():
        files.write(folder / "run.json", files.line(doc))
    chat = labchat.Chat(labchat.standing(), os.environ, change=None if line is None else (line["old"], line["new"]))
    asking = _Asking(folder, chat, trial)
    if trial is not None:
        _ask_line(asking, name, asked, misses)
        return
    lost = files.read_lines(data / "made" / "thrown.jsonl") if name == "first" else []
    asking.ask(asked, "id", "rows.jsonl", len(lost))
    if lost:
        asking.ask(lost, "wording", "thrown.jsonl")
    print(f"the run {name} is whole: {len(asked)} questions" + (f" and {len(lost)} that were thrown out" if name == "first" else ""))


# ---- a trial of a changed line


def most(misses: int, mended: int, broken: int) -> bool:
    """Whether a changed line fixes most of the misses: those it mends less those it breaks are more than half of them."""
    return 2 * (mended - broken) > misses


def _missed(data: pathlib.Path, asked: Sequence[Doc]) -> list[Doc]:
    """The questions the first run got wrong. A first run that decides nothing gives none."""
    rows, _ = _whole_lines(data / "runs" / "first" / "rows.jsonl")
    decide(asked, rows)
    return [question for question, row in zip(asked, rows, strict=True) if row["outcome"] != "right"]


def _ask_line(asking: _Asking, name: str, asked: Sequence[Doc], misses: Sequence[Doc]) -> None:
    """The misses first. The rest is asked only when enough of them are mended for the line to count at all."""
    ids = {question["id"] for question in misses}
    order = [*misses, *(question for question in asked if question["id"] not in ids)]
    before, _ = _whole_lines(asking.folder / "rows.jsonl")
    _done(before, [question["id"] for question in order], "rows.jsonl")
    rows = before if len(before) > len(misses) else asking.ask(misses, "id", "rows.jsonl", len(order) - len(misses))
    mended = sum(row["outcome"] == "right" for row in rows[: len(misses)])
    goes_on = most(len(misses), mended, 0)
    if not goes_on and len(rows) > len(misses):
        raise Refused(f"rows.jsonl is not this run's: {rows[len(misses)]['id']}")
    if goes_on:
        rows = asking.ask(order, "id", "rows.jsonl")
    broken = sum(row["outcome"] != "right" for row in rows[len(misses) :])
    doc = {"asked": "all" if goes_on else "misses", "broken": broken, "fixes_most": most(len(misses), mended, broken), "mended": mended, "misses": len(misses),
           "name": name, "schema": "lab-chat-model.line/1"}
    files.write(asking.folder / "line.json", files.line(doc))
    print(f"{name} mends {mended} of {len(misses)} misses" + (f" and breaks {broken} others" if goes_on else "; the rest was not asked"))
    print(files.line(doc), end="")


# ---- the decision


def decide(asked: Sequence[Doc], rows: Iterable[Doc]) -> Doc:
    """Ends when enough of all the questions and enough of every group's are right, and goes on otherwise. Refused when
    the rows are not one for each question, are a trial's, or hold too many calls with no reply."""
    rows = list(rows)
    if any(row["trial"] is not None for row in rows):
        raise Refused("a trial of a changed text decides nothing")
    known, by_id = {question["id"] for question in asked}, {}
    for row in rows:
        if row["id"] not in known or row["id"] in by_id:
            raise Refused(f"rows.jsonl is not this run's: {row['id']}")
        by_id[row["id"]] = row
    _none_missing([question["id"] for question in asked], by_id)
    silent = sum(row["outcome"] == "no_reply" for row in rows)
    if silent > settled.MOST_NO_REPLY:
        raise Refused(f"{silent} calls got no reply; that measures the Mac and not the model")
    groups = dict.fromkeys(settled.GROUPS, 0)
    for question in asked:
        groups[question["group"]] += by_id[question["id"]]["outcome"] == "right"
    whole = sum(groups.values())
    ends = whole >= settled.ALL_NEEDED and all(count >= settled.GROUP_NEEDED for count in groups.values())
    return {"all": whole, "all_needed": settled.ALL_NEEDED, "decision": "ends" if ends else "goes on", "group_needed": settled.GROUP_NEEDED, "groups": groups,
            "no_reply": silent}


def _none_missing(ids: Sequence[str], have: Iterable[str]) -> None:
    have = set(have)
    missing = [one for one in ids if one not in have]
    if missing:
        raise Refused(f"{len(missing)} rows are missing, the first is {missing[0]}")


def _score(asked: Sequence[Doc], by_id: Mapping[str, Doc]) -> Doc:
    """Asked, right, the command right whatever its arguments, and every outcome."""
    outcomes = collections.Counter(by_id[question["id"]]["outcome"] for question in asked)
    return {"asked": len(asked), "command_right": sum(_names_it(question, by_id) for question in asked), "outcomes": dict(outcomes), "right": outcomes["right"]}


def _names_it(question: Doc, by_id: Mapping[str, Doc]) -> bool:
    return bool(labchat.named(by_id[question["id"]]["reply"]) == question["command"])


def _by_command(asked: Sequence[Doc], commands: Iterable[str], by_id: Mapping[str, Doc]) -> Doc:
    return {command: _score([question for question in asked if question["command"] == command], by_id) for command in commands}


def _floor(asked: Sequence[Doc], by_id: Mapping[str, Doc]) -> Doc:
    """How often the lab's keyword table gives the label's command, and beside it how often the model names it."""
    def pair(some: Sequence[Doc]) -> list[int]:
        return [sum(labchat.floor(question) == question["command"] for question in some), sum(_names_it(question, by_id) for question in some)]

    own = [question for question in asked if question["group"] in settled.OWN]
    table, model = pair(own)
    apart = {group: pair([question for question in asked if question["group"] == group]) for group in settled.GROUPS if group not in settled.OWN}
    return {"apart": apart, "keyword_table": table, "model": model, "questions": len(own)}


def _second(data: pathlib.Path, asked: Sequence[Doc], first: Mapping[str, Doc]) -> Doc | None:
    """What a second run changed, or None while there is no whole one."""
    folder = data / "runs" / "second"
    doc = files.read_one(folder / "run.json")
    if doc is None:
        return None
    if doc["set"] != files.digest(data / "made" / "set.jsonl"):
        raise Refused("the second run was started with another set")
    rows, _ = _whole_lines(folder / "rows.jsonl")
    _done(rows, [question["id"] for question in asked], "the second run's rows.jsonl")
    if len(rows) < len(asked):
        print(f"the second run is not whole: {len(rows)} rows of {len(asked)}, and it is not counted")
        return None
    groups = {group: [0, 0] for group in settled.GROUPS}
    for question, row in zip(asked, rows, strict=True):
        was = first[question["id"]]
        groups[question["group"]][0] += (row["reply"], row["cut"]) != (was["reply"], was["cut"])
        groups[question["group"]][1] += row["outcome"] != was["outcome"]
    try:
        decision = decide(asked, rows)["decision"]
    except Refused as wrong:
        print(f"the second run alone decides nothing: {wrong}")
        decision = None
    return {"asked": len(rows), "decision": decision, "groups": groups, "outcomes_differ": sum(two for _, two in groups.values()),
            "replies_differ": sum(one for one, _ in groups.values())}


def decide_run(data: pathlib.Path) -> None:
    """Counts the first run and writes the decision, the counts and the misses."""
    asked, folder = questions.closed(data), data / "runs" / "first"
    doc = files.read_one(folder / "run.json")
    if doc is None:
        raise Refused("there is no first run yet")
    if doc["line"] is not None:
        raise Refused("a trial of a changed text decides nothing")
    set_hash = files.digest(data / "made" / "set.jsonl")
    if doc["set"] != set_hash or doc["thrown"] != files.digest(data / "made" / "thrown.jsonl"):
        raise Refused("this run was started with another set")
    rows, size = _whole_lines(folder / "rows.jsonl")
    decided = decide(asked, rows)
    by_id = {row["id"]: row for row in rows}
    lost, lost_rows = files.read_lines(data / "made" / "thrown.jsonl"), _whole_lines(folder / "thrown.jsonl")[0]
    _done(lost_rows, [question["wording"] for question in lost], "thrown.jsonl")
    _none_missing([question["wording"] for question in lost], [row["id"] for row in lost_rows])
    rows_hash = files.digest_of((folder / "rows.jsonl").read_bytes()[:size])

    groups = {}
    for group in settled.GROUPS:
        mine = [question for question in asked if question["group"] == group]
        commands = settled.MADE_UP if group == "H5" else settled.FORMS if group in settled.OWN else ("none",)
        whole = _score(mine, by_id)
        groups[group] = {"asked": whole["asked"], "commands": _by_command(mine, commands, by_id), "outcomes": whole["outcomes"], "right": whole["right"]}
    own = [question for question in asked if question["group"] in settled.OWN]
    right = {row["id"] for row in lost_rows if row["outcome"] == "right"}
    thrown = {group: {"asked": sum(question["group"] == group for question in lost),
                      "right": sum(question["group"] == group and question["wording"] in right for question in lost)} for group in settled.GROUPS}
    took = [row["ms"] for row in (*rows, *lost_rows)]
    counts = {"commands": _by_command(own, settled.FORMS, by_id), "floor": _floor(asked, by_id), "groups": groups,
              "pace": {"calls": len(took), "ms_middle": statistics.median_low(took), "ms_slowest": max(took)}, "rows": rows_hash,
              "schema": "lab-chat-model.counts/1", "second": _second(data, asked, by_id), "set": set_hash, "thrown": thrown}
    decision = {**decided, "lab": doc["lab"]["version"], "model": doc["model"]["digest"], "rows": rows_hash, "schema": "lab-chat-model.decision/1", "set": set_hash}

    result = data / "result"
    files.write_lines(result / "misses.jsonl", _misses(asked, by_id))
    files.write(result / "counts.json", files.line(counts))
    files.write(result / "decision.json", files.line(decision))
    _print_counts(decision, counts)


def _misses(asked: Sequence[Doc], by_id: Mapping[str, Doc]) -> list[Doc]:
    """Every question that is not right with what came of it, by group, command and outcome."""
    out = []
    for question in asked:
        row = by_id[question["id"]]
        if row["outcome"] != "right":
            out.append({**{name: question[name] for name in ("args", "command", "form", "group", "id", "last", "menu", "more", "question")},
                        **{name: row[name] for name in ("cut", "outcome", "reply")}, "ran": [row["command"], row["args"]]})
    commands = [*settled.FORMS, *settled.MADE_UP, "none"]
    return sorted(out, key=lambda one: (one["group"], commands.index(one["command"]), one["outcome"], one["id"]))


# ---- the counts on a screen


def _share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f} in 100" if whole else "none asked"


def _rest(score: Doc) -> str:
    return ", ".join(f"{outcome} {count}" for outcome, count in sorted(score["outcomes"].items()) if outcome != "right")


def _print_counts(decision: Doc, counts: Doc) -> None:
    say = functools.partial(print, sep="")
    floor, pace, second = counts["floor"], counts["pace"], counts["second"]
    asked = sum(group["asked"] for group in counts["groups"].values())
    say(f"The measurement {decision['decision']}: {decision['all']} of {asked} right. To end, it needs {decision['all_needed']}, "
        f"with {decision['group_needed']} or more in every group.")
    say(f"Calls with no reply: {decision['no_reply']}.")
    if floor["keyword_table"] >= floor["model"]:
        say(f"The lab's keyword table does as well as the model or better: {floor['keyword_table']} against {floor['model']} of {floor['questions']}.")
    say("\nEach group, and what the rest came out as")
    for name, group in counts["groups"].items():
        say(f"  {name}  {group['right']:>4} of {group['asked']}  {_rest(group)}".rstrip())
    say("\nEach command over H1 to H4 and H6; no rule hangs on it")
    for name, score in counts["commands"].items():
        say(f"  {name:<12} {score['right']:>4} of {score['asked']}  {_rest(score)}".rstrip())
    say("\nEach command in each of those groups, right of asked")
    say("  " + " " * 12 + "".join(f"{group:>10}" for group in settled.OWN))
    for name in settled.FORMS:
        cells = [counts["groups"][group]["commands"][name] for group in settled.OWN]
        say(f"  {name:<12}" + "".join(f"{cell['right']:>5} /{cell['asked']:>3}" for cell in cells))
    say("\nThe right command, whatever its arguments: the lab's keyword table, and the model")
    say(f"  H1 to H4 and H6  {floor['keyword_table']} and {floor['model']} of {floor['questions']}")
    for name, (table, model) in floor["apart"].items():
        say(f"  {name:<15}  {table} and {model} of {counts['groups'][name]['asked']}")
    say("\nThe questions that were thrown out, by the label they had; they count for nothing else")
    for name, lost in counts["thrown"].items():
        kept = counts["groups"][name]
        say(f"  {name}  {lost['right']} of {lost['asked']} right ({_share(lost['right'], lost['asked'])}); the kept ones {_share(kept['right'], kept['asked'])}")
    say(f"\nThe pace: {pace['calls']} calls; the middle one took {pace['ms_middle']} ms, the slowest {pace['ms_slowest']} ms.")
    if second is not None:
        say(f"The second run: {second['replies_differ']} of {second['asked']} replies differ, and {second['outcomes_differ']} outcomes.")
        for name, (replies, outcomes) in second["groups"].items():
            if replies or outcomes:
                say(f"  {name}  {replies} replies, {outcomes} outcomes")
        if second["decision"] not in (None, decision["decision"]):
            say(f"the second run would say {second['decision']}: the result lies on the line")
