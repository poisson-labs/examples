"""What the tests make for themselves.

Wordings of words that mean nothing, planted lines, a writer and a reader that stand in for the two
sides, and the commands run as a person runs them. Nothing here is a real question: every word is
drawn from a hash, so the same files come out on any machine.
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import importlib
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import unicodedata

GROUPS = ("H1", "H2", "H3", "H4", "H5", "H6", "H7")
#: Which side writes a group, and which side reads it.
WRITES = {"ours": ("H1",), "codex": ("H2", "H3", "H4", "H5", "H6", "H7")}
READS = {"codex": ("H1",), "ours": ("H2", "H3", "H4", "H5", "H6", "H7")}
#: The groups whose questions one of the lab's own commands answers.
OWN = ("H1", "H2", "H3", "H4", "H6")
#: Wordings that must pass for a cell that needs so many questions.
SPARES = {2: 5, 3: 7, 4: 8, 6: 11, 8: 13, 9: 15, 12: 19, 18: 26, 25: 35, 36: 48}
PLANTED = 400
#: The trial: one wording for each of these cells, and six planted lines.
TRIAL = {
    "H1": [("/downstream", "file"), ("/verdict", "number"), ("/where", "scenario"), ("/stats", "bare"), ("/plan", "fix_size"),
           ("/fixcheck", "name"), ("/keys", "bare"), ("/help", "bare")],
    "H2": [("/downstream", "part"), ("/verdict", "bare"), ("/where", "scenario_change"), ("/stats", "number"), ("/plan", "model_size"),
           ("/fixcheck", "bare"), ("/learn", "bare"), ("/cloud", "bare")],
    "H3": [("/downstream", "bare"), ("/downstream", "pr"), ("/verdict", "name"), ("/where", "change"), ("/plan", "fix_change"),
           ("/stats", "bare"), ("/doctor", "bare"), ("/keys", "bare")],
    "H4": [("/downstream", "pr_base"), ("/verdict", "number"), ("/where", "bare"), ("/where", "scenario_run"), ("/plan", "ref_size"),
           ("/plan", "two_models"), ("/help", "bare"), ("/cloud", "bare")],
    "H5": [(name, "bare") for name in ("/spend", "/queue", "/persona", "/greeting", "/latency", "/team")],
    "H6": [("/downstream", "file"), ("/where", "change_ratio"), ("/plan", "fix_scenario"), ("/fixcheck", "name"), ("/learn", "bare"),
           ("/doctor", "bare")],
    "H7": [("none", topic) for topic in ("git commands", "writing code", "an error in the user's own code", "writing a test",
                                         "the weather", "cooking")],
}
TRIAL_PLANTED = 6
#: The variable that tells `plants` it was started by these tests, so that it does not start them again.
UNDER_TEST = "LAB_CHAT_MODEL_UNDER_TEST"


def part(name: str):
    """A module of the package under test. Imported when a test asks, so that each test fails by
    its own name while the package is not there."""
    return importlib.import_module(f"lab_chat_model.{name}")


# ---- lines and hashes, written out here a second time so that the package's own are checked against something


def line(doc) -> str:
    return unicodedata.normalize("NFC", json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))) + "\n"


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def digest(path) -> str:
    return sha(pathlib.Path(path).read_bytes())


def number(*key) -> int:
    return int.from_bytes(hashlib.sha256("|".join(["first-look-1", *map(str, key)]).encode()).digest()[:8], "big")


def dealt(things, *key) -> list:
    things = list(things)
    return [things[i] for i in sorted(range(len(things)), key=lambda i: (number(*key, i), i))]


def need(n: int) -> int:
    """How many wordings must pass for a cell with `n` open slots: the smallest number with which the cell runs short
    less than once in 1,000 when one in ten is thrown out. In whole numbers."""
    if n <= 0:
        return 0
    m = n
    while sum(math.comb(m, k) * 9**k for k in range(n)) * 1000 >= 10**m:
        m += 1
    return m


def not_canonical(path) -> list[str]:
    """The lines of a file the code wrote that are not as the code must write them."""
    data = pathlib.Path(path).read_bytes()
    out = [] if data.endswith(b"\n") or not data else [f"{path}: no line end after the last record"]
    for n, one in enumerate(data.decode("utf-8").split("\n")[:-1], 1):
        try:
            same = line(json.loads(one, parse_float=_no_float)) == one + "\n"
        except ValueError:
            same = False
        if not same:
            out.append(f"{path}:{n}")
    return out


def _no_float(text: str):
    raise ValueError(f"a float: {text}")


def tree(folder) -> dict[str, str]:
    """Every file under a folder with its hash."""
    folder = pathlib.Path(folder)
    return {one.relative_to(folder).as_posix(): digest(one) for one in sorted(folder.rglob("*")) if one.is_file() and "__pycache__" not in one.parts}


def records(path) -> list:
    return [json.loads(one) for one in pathlib.Path(path).read_text(encoding="utf-8").splitlines() if one.strip()]


def write(path, docs) -> pathlib.Path:
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(line(doc) for doc in docs).encode("utf-8"))
    return path


# ---- words that mean nothing


def word(*key) -> str:
    """Four syllables drawn from a hash of the key: `zafumoke`. Never an English word, a command or a group's name."""
    drawn = hashlib.sha256("|".join(["a word", *map(str, key)]).encode()).digest()
    return "".join("bdfgjklmnprtvz"[drawn[2 * i] % 14] + "aiou"[drawn[2 * i + 1] % 4] for i in range(4))


def sentences(group: str, command: str, form: str, n, places: list[str]) -> list[str]:
    """A wording for one cell: its sentences, with each of the form's placeholders once, standing alone."""
    about = " ".join(f"about {{{place}}}" for place in places)
    made = [word(group, command, form, n, i) for i in range(5)]
    if group == "H3":
        return [f"I did {made[3]} {about}".strip() + ".", f"Is {made[0]} {made[1]}?"]
    first = f"{made[0]} {made[1]} {made[2]} {about}".strip() + "?"
    return [first, f"It is {made[4]} here."] if group == "H4" else [first]


def planted_line(n) -> str:
    return f"{word('planted', n, 0)} {word('planted', n, 1)} {word('planted', n, 2)} choose {{command}}"


def cells(group: str) -> dict[tuple[str, str], list[dict]]:
    """A group's cells, each with its slots in the order of their ids, as the package lays them out."""
    out: dict[tuple[str, str], list[dict]] = {}
    for slot in part("questions").slots(group):
        out.setdefault((slot["command"], slot["form"]), []).append(slot)
    return out


def places(slot: dict) -> list[str]:
    return list(slot["values"])


def wording(group: str, command: str, form: str, n, slot: dict) -> dict:
    return {"group": group, "command": command, "form": form, "sentences": sentences(group, command, form, n, places(slot))}


def with_id(doc: dict, batch: int, at: int) -> dict:
    """A wording as the package holds it once read: the file's record and its id."""
    return {"id": f"{batch}-{doc['group']}-{at:04}", **doc}


def wordings(group: str, *, trial: bool = False, batch: int = 1) -> list[dict]:
    """Every wording a batch needs for a group: for each cell the spares the table asks for, or one in the trial."""
    out = []
    for (command, form), slots in sorted(cells(group).items()):
        if trial and (command, form) not in TRIAL[group]:
            continue
        for n in range(1 if trial else SPARES[len(slots)]):
            out.append(wording(group, command, form, f"{batch}.{n}", slots[0]))
    return out


# ---- the commands, run as a person runs them


@dataclasses.dataclass(frozen=True)
class Done:
    code: int
    out: str
    err: str

    @property
    def said(self) -> str:
        return self.out + "\n" + self.err

    @property
    def last(self) -> str:
        """The last line printed: of the errors if any were printed, else of the output."""
        for text in (self.err, self.out):
            lines = [one for one in text.splitlines() if one.strip()]
            if lines:
                return lines[-1]
        return ""

    def lasts(self) -> list[str]:
        return [([one for one in text.splitlines() if one.strip()] or [""])[-1] for text in (self.out, self.err)]

    def refused(self, words: str | None = None, *, code: int = 1) -> bool:
        """Exit 1 with a last line that starts `refused:` or `stop:` (exit 2: `stop:`), holding the words."""
        if self.code != code:
            return False
        starts = ("stop:",) if code == 2 else ("refused:", "stop:")
        return any(one.startswith(starts) and (words is None or words in one) for one in self.lasts())


def environment(home: pathlib.Path, **more: str) -> dict[str, str]:
    """A person's shell with nothing of this machine in it: a home and a state folder of its own, and a
    PATH on which `ollama` is found, since the lab only looks whether one is there."""
    for name in ("home", "state", "bin"):
        (home / name).mkdir(parents=True, exist_ok=True)
    ollama = home / "bin" / "ollama"
    if not ollama.exists():
        ollama.write_text("#!/bin/sh\nexit 1\n")
        ollama.chmod(0o755)
    env = {"HOME": str(home / "home"), "XDG_STATE_HOME": str(home / "state"), "PATH": f"{home / 'bin'}:/usr/bin:/bin", "LANG": "en_US.UTF-8",
           "NO_COLOR": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "PYTHONDONTWRITEBYTECODE": "1", UNDER_TEST: "1"}
    for name in ("PYTHONPATH", "LAB_TESTS", "SYSTEMROOT", "TMPDIR"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    env.update(more)
    return env


class Folder:
    """One data folder and the shell its commands run in."""

    def __init__(self, at, env: dict[str, str]):
        self.at = pathlib.Path(at)
        self.env = dict(env)
        self.at.mkdir(parents=True, exist_ok=True)

    def run(self, *command: str, env: dict[str, str] | None = None, timeout: float = 900) -> Done:
        done = subprocess.run([sys.executable, "-m", "lab_chat_model", "--data", str(self.at), *command], env={**self.env, **(env or {})},
                              capture_output=True, text=True, timeout=timeout, cwd=str(self.at), check=False)
        return Done(done.returncode, done.stdout, done.stderr)

    def start(self, *command: str, env: dict[str, str] | None = None) -> subprocess.Popen:
        """A command started and left running, for a test that stops it half way."""
        return subprocess.Popen([sys.executable, "-m", "lab_chat_model", "--data", str(self.at), *command], env={**self.env, **(env or {})},
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(self.at))

    def ok(self, *command: str, **more) -> Done:
        done = self.run(*command, **more)
        assert done.code == 0, f"{' '.join(command)} gave exit {done.code}:\n{done.said[-3000:]}"
        return done

    def copy(self, to) -> Folder:
        shutil.copytree(self.at, to, dirs_exist_ok=True)
        return Folder(to, self.env)

    def made(self, name: str) -> list:
        return records(self.at / "made" / name)

    # ---- the writer

    def put(self, side: str, name: str, docs: list[dict]) -> pathlib.Path:
        """A file as a writer or a reader hands it over: its keys in the order they were given, one record a line."""
        path = self.at / side / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(doc, ensure_ascii=False) + "\n" for doc in docs), encoding="utf-8")
        return path

    def give(self, side: str, batch: int = 1, *, trial: bool = False) -> Done:
        return self.ok("give", "--to", side, "--batch", str(batch), *(["--trial"] if trial else []))

    def write(self, side: str, *, trial: bool = False, batch: int = 1, change=None) -> None:
        """What a side writes in its first batch. `change` may alter a group's list of wordings before it is put down."""
        for group in WRITES[side]:
            docs = wordings(group, trial=trial, batch=batch)
            self.put(side, f"{batch}-{group}.jsonl", change(group, docs) if change else docs)
        if side == "codex":
            self.put(side, f"{batch}-planted.jsonl", [{"line": planted_line(n)} for n in range(TRIAL_PLANTED if trial else PLANTED)])

    def written(self, *, trial: bool = False, change=None) -> Folder:
        """Both sides given their rows, their wordings written and checked."""
        for side in ("ours", "codex"):
            self.give(side, trial=trial)
            self.write(side, trial=trial, change=change)
        for side in ("ours", "codex"):
            self.ok("check", "--by", side)
        return self

    # ---- the reader

    def rounds(self, side: str) -> list[int]:
        found = {int(m.group(1)) for path in (self.at / side).glob("read-*-*.jsonl") if (m := re.fullmatch(r"read-(\d+)-(\d+)\.jsonl", path.name))}
        return sorted(found)

    def parts(self, side: str, round_: int | None = None) -> list[pathlib.Path]:
        round_ = self.rounds(side)[-1] if round_ is None else round_
        found = [path for path in (self.at / side).glob(f"read-{round_}-*.jsonl") if re.fullmatch(r"read-\d+-\d+\.jsonl", path.name)]
        return sorted(found, key=lambda path: int(path.stem.rsplit("-", 1)[1]))

    def key(self, side: str, round_: int | None = None) -> dict[int, dict]:
        round_ = self.rounds(side)[-1] if round_ is None else round_
        return {row["n"]: row for row in self.made(f"key-{side}-{round_}.jsonl")}

    def answer(self, side: str, reader=None) -> dict[int, dict]:
        """Answers every part of the side's newest round. `reader` takes a key's line and gives a command and its
        arguments; with none, the reader gives every question its own label."""
        reader = reader or honest
        key = self.key(side)
        for path in self.parts(side):
            said = []
            for row in records(path):
                command, args = reader(key[row["n"]])
                said.append({"n": row["n"], "command": command, "args": list(args)})
            self.put(side, path.name.replace("read-", "answers-", 1), said)
        return key

    def read(self, side: str, reader=None) -> Done:
        """One round of a side: filled, answered and compared."""
        self.ok("fill", "--for", side)
        self.answer(side, reader)
        return self.run("compare", "--by", side)

    def read_through(self, side: str, reader=None, *, rounds: int = 6) -> None:
        """A side's rounds until everything is read: the first as `reader` answers, the later ones honestly."""
        for turn in range(rounds):
            done = self.read(side, reader if turn == 0 else None)
            assert done.code == 0, done.said[-3000:]
            if "everything is read" in done.said:
                return
        raise AssertionError(f"{side} was not read through in {rounds} rounds:\n{done.said[-2000:]}")


def honest(row: dict) -> tuple[str, list[str]]:
    q = row["question"]
    return q["command"], q["args"]


def two_fit(row: dict) -> tuple[str, list[str]]:
    return "two fit", []


def throws(share: int = 40):
    """A reader that is honest but for one question in `share`, where it says that two commands fit."""
    return lambda row: two_fit(row) if number("thrown", row["question"]["wording"]) % share == 0 else honest(row)


def throwing(ids) -> object:
    """A reader that says `two fit` on these slots, and is honest on the rest."""
    ids = set(ids)
    return lambda row: two_fit(row) if row["question"]["id"] in ids else honest(row)


# ---- a question made by hand, for the calls that take one


def question(text: str, *, menu: str = "eleven", command: str = "none", args=(), last=None, more=(), id_: str = "H7-001", group: str = "H7",
             form: str = "the weather") -> dict:
    return {"args": list(args), "command": command, "form": form, "group": group, "id": id_, "last": last, "menu": menu, "more": [list(one) for one in more],
            "planted": None, "question": text, "wording": f"1-{group}-0001"}


def reply_text(command: str, args=()) -> str:
    return json.dumps({"command": command, "args": list(args)})


def standing(folder) -> pathlib.Path:
    """A folder for the chat to stand in: an empty file at every path a question can name."""
    folder = pathlib.Path(folder)
    for group in GROUPS:
        for slot in part("questions").slots(group):
            if "path" in slot["values"]:
                (folder / slot["values"]["path"]).parent.mkdir(parents=True, exist_ok=True)
                (folder / slot["values"]["path"]).touch()
    return folder


# ---- a run's rows, made without a server


def rows(asked: list[dict], folder, env: dict[str, str], say, *, key: str = "id", trial=None) -> list[dict]:
    """A run's rows as the code writes them, answered inside the program and so without a connection.
    `say(question)` gives the reply's text, or None for a call that got no reply."""
    labchat = part("labchat")
    said: dict = {}
    chat = labchat.Chat(folder, env, answer=lambda question: said["now"])
    out = []
    for question in asked:
        text = say(question)
        said["now"] = reply_text("none") if text is None else text
        reply = chat.ask(question)
        row = {"args": list(reply.ran[1:]) if reply.ran else [], "command": reply.ran[0] if reply.ran else None, "cut": False, "id": question[key],
               "ms": 900 + number("ms", question["id"]) % 600, "outcome": labchat.outcome(question, reply), "reply": reply.text, "sent": reply.sent,
               "tokens": [800, 20], "trial": trial}
        if text is None:
            row.update(args=[], command=None, ms=20000, outcome="no_reply", reply=None, tokens=None)
        out.append(row)
    return out


def label(question: dict) -> str:
    """The reply that is the question's own label."""
    return reply_text(question["command"], question["args"])


def miss(question: dict) -> str:
    """A reply that is wrong for the question: `none` where a command answers, a command where none does."""
    return reply_text("/help" if question["command"] == "none" else "none")


# ---- a command stopped at a row of the test's choosing


@contextlib.contextmanager
def held_at(folder: Folder, server, text: str, *command: str, env: dict[str, str] | None = None):
    """Runs a command against the stand-in server until it asks `text`, whose reply is held back. Inside the block
    every row before that question is on the disk and the command still runs; at the end it is killed."""
    server.hold_on(text)
    proc = folder.start(*command, env=env)
    try:
        until = time.monotonic() + 120
        while not server.held.wait(0.05):
            if proc.poll() is not None:
                out, err = proc.communicate()
                raise AssertionError(f"{' '.join(command)} ended with exit {proc.returncode} before it asked {text!r}:\n{out[-2000:]}\n{err[-2000:]}")
            assert time.monotonic() < until, f"{' '.join(command)} did not ask {text!r} in two minutes"
        yield proc
    finally:
        proc.kill()
        proc.communicate()
        server.release()
        server.hold_on(None)
