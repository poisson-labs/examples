"""The questions: where each one stands, how its words are checked and read, and the finished set.

A slot is one place in a group's 400: everything about a question but its words. A wording is the words, with
placeholders. A question is a wording in a slot. One side writes a group's wordings and the other reads the questions
made of them; a question the reader does not answer with its own label is thrown out, and its slot takes the next
wording. What is done is read off the files, so any command can be given again.
"""

from __future__ import annotations

import collections
import dataclasses
import functools
import math
import pathlib
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from poisson_break import changes

from . import files, labchat, near, settled
from .files import Refused, dealt, number

Doc = dict[str, Any]
Cell = tuple[str, str]
PLACE = re.compile(r"\{([a-z_0-9]+)\}")

# ---- the 400 slots of a group


def _filled(text: str, values: Mapping[str, str]) -> str:
    for name, value in values.items():
        text = text.replace("{" + name + "}", value)
    return text


def cells(group: str) -> dict[Cell, int]:
    """A group's cells, a command in one form each, with how many questions each needs."""
    if group == "H5":
        return {(name, "bare"): settled.MADE_UP_TIMES for name in settled.MADE_UP}
    if group == "H7":
        return {("none", topic): settled.TOPIC_TIMES for topic in settled.TOPICS}
    return {(command, form): count for command, forms in settled.FORMS.items() for form, _, count in forms}


def places(cell: Cell) -> list[str]:
    """The placeholders of a cell's form, in the order of its arguments."""
    return PLACE.findall(settled.ARGS.get(cell, ""))


def _rows(group: str) -> list[tuple[str, str, str]]:
    """A group's cells written out as often as they are asked, each beside the list it stands on."""
    def lists(shares: Sequence[int], *key: str) -> list[str]:
        return dealt([menu for menu, count in zip(settled.MENUS, shares, strict=True) for _ in range(count)], *key, "menu")

    if group == "H5":
        return [(name, "bare", settled.MADE_UP_MENU) for name in settled.MADE_UP for _ in range(settled.MADE_UP_TIMES)]
    if group == "H7":
        topics = [topic for topic in settled.TOPICS for _ in range(settled.TOPIC_TIMES)]
        return [("none", topic, menu) for topic, menu in zip(topics, lists(settled.TOPIC_SHARES, group), strict=True)]
    out = []
    for command, forms in settled.FORMS.items():
        written = [form for form, _, count in forms for _ in range(count)]
        out += [(command, form, menu) for form, menu in zip(written, lists(settled.SHARES[command], group, command), strict=True)]
    return out


def _last_answer(kind: str, slot: str) -> Doc:
    """What the chat holds of an answer it gave just before, in the shape it makes for that kind."""
    def pick(pool: Sequence[str], *what: str) -> str:
        return pool[number(slot, "last", *what) % len(pool)]

    if kind == "verdict":
        return {"kind": kind, "label": pick(settled.EDITS), "names": []}
    if kind == "where":
        seed = number(slot, "last", "seed") % (2 * settled.SEEDS)
        return {"kind": kind, "label": "where", "names": [f"seed {seed}"] if seed < settled.SEEDS else []}
    part = pick(settled.VALUES["part"], "part")
    label = f"{part}, as a part" if number(slot, "last", "how") % 2 else f"{pick(settled.VALUES['path'], 'path')}, as a file"
    tools = dealt(settled.TOOLS, slot, "last", "tools")[: 1 + number(slot, "last", "n") % settled.MOST_TOOLS]
    seen = dealt(settled.VALUES["scenario"], slot, "last", "scenarios")[: number(slot, "last", "m") % (settled.MOST_SCENARIOS + 1)]
    return {"kind": kind, "label": label, "names": [f"service:{part}", *(f"tool:{one}" for one in tools), *seen]}


@functools.cache
def _slots(group: str) -> tuple[Doc, ...]:
    rows = dealt(_rows(group), group, "place")
    holds = {at for menu, count in settled.LAST[group].items()
             for at in dealt([at for at, row in enumerate(rows) if row[2] == menu], group, "last", menu)[:count]}
    pools = {name: dealt(values, group, "value", name) for name, values in settled.VALUES.items()}
    taken: collections.Counter[str] = collections.Counter()
    turn, out = 0, []
    for at, (command, form, menu) in enumerate(rows):
        slot: Doc = {"id": f"{group}-{at + 1:03}", "group": group, "command": command, "form": form, "menu": menu, "last": None, "values": {}}
        if at in holds:
            kind = settled.KINDS[0]
            if menu != "four" and group != "H6":
                kind = settled.KINDS[turn % len(settled.KINDS)]
                turn += 1
            slot["last"] = _last_answer(kind, slot["id"])
        for name in places((command, form)):
            pool = name.removesuffix("_2")
            slot["values"][name] = pools[pool][taken[pool] % len(pools[pool])]
            taken[pool] += 1
        out.append(slot)
    return tuple(out)


def slots(group: str) -> list[Doc]:
    """A group's 400 slots in the order of their ids. The same every time."""
    return [{**slot, "last": slot["last"] and {**slot["last"], "names": list(slot["last"]["names"])}, "values": dict(slot["values"])} for slot in _slots(group)]


@functools.cache
def _slot_of() -> dict[str, Doc]:
    return {slot["id"]: slot for group in settled.GROUPS for slot in _slots(group)}


@functools.cache
def _first_slot(group: str, cell: Cell) -> Doc:
    return next(slot for slot in _slots(group) if (slot["command"], slot["form"]) == cell)


# ---- a wording's faults, near copies aside

COMMAND = re.compile(r"(?<![\w/.~-])/[^\W\d_]")
OPTION = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
HOW_MANY = {(1, 2): "one or two", (2, 2): "two", (2, 3): "two or three"}


def _alone(text: str) -> str:
    """A pattern that finds a text standing alone: after a space, `(` or nothing, before a space, a mark or nothing."""
    return r"(?<![^\s(])" + re.escape(text) + r"(?![^\s.,;:?!)])"


def _holds(text: str, value: str) -> bool:
    return re.search(_alone(value), text) is not None


def _clean(sentence: str) -> bool:
    return len(sentence.splitlines()) == 1 and sentence == sentence.strip() and unicodedata.is_normalized("NFC", sentence)


def _names_a_command(text: str) -> bool:
    return COMMAND.search(text) is not None or not labchat.options().isdisjoint(OPTION.findall(text))


def _places_wrong(text: str, wanted: Sequence[str]) -> str | None:
    """The fault of the placeholders in a text that must hold each of `wanted` once and no other brace."""
    if sorted(PLACE.findall(text)) != sorted(wanted) or re.search(r"[{}]", PLACE.sub("", text)):
        return "placeholders: needs " + (", ".join("{" + name + "}" for name in wanted) or "none")
    return next(("{" + name + "} must stand alone" for name in wanted if not _holds(text, "{" + name + "}")), None)


def _as_sent(group: str, sentences: Sequence[str]) -> str:
    """The text the model gets: the sentences joined by one space, then the two that are swapped or the rest cut off."""
    text = {"input": " ".join(sentences)}
    if group == "H3":
        return str(changes.reordered(text, seed=0))
    return str(changes.cut_short(text, seed=0)) if group == "H4" else text["input"]


def _condition_holds(group: str, sentences: Sequence[str]) -> bool:
    """Whether what was done to the text is what was meant: two sentences the other way round, or exactly the first."""
    want = " ".join(reversed(sentences)) if group == "H3" else sentences[0] if group == "H4" else " ".join(sentences)
    return _as_sent(group, sentences) == want


def _plain_fault(doc: Any) -> str | None:
    """The first fault that can be told from the words alone."""
    if not isinstance(doc, dict) or set(doc) - {"id"} != {"command", "form", "group", "sentences"}:
        return "not a wording"
    group, cell, sentences = doc["group"], (doc["command"], doc["form"]), doc["sentences"]
    if not all(isinstance(one, str) for one in (group, *cell)) or not isinstance(sentences, list) or not all(isinstance(one, str) for one in sentences):
        return "not a wording"
    if group not in settled.GROUPS or cell not in cells(group):
        return "no such row"
    least, most = settled.SENTENCES[group]
    if not least <= len(sentences) <= most:
        return f"{group} takes {HOW_MANY[least, most]} sentences"
    if not all(_clean(one) and one.endswith((".", "?", "!")) for one in sentences):
        return "not a clean sentence"
    wrong = _places_wrong(" ".join(sentences), places(cell))
    if wrong is None and group in ("H3", "H4"):
        wrong = _places_wrong(sentences[0], places(cell))
    if wrong is not None:
        return wrong
    if _names_a_command(" ".join(sentences)):
        return "names a command or an option"
    return None if _condition_holds(group, sentences) else "the condition breaks it"


def fault(wording: Any) -> str | None:
    """A wording's first fault, near copies aside, or None. Its label is tried in the first slot of its cell."""
    plain = _plain_fault(wording)
    if plain is not None:
        return plain
    try:
        _question(_first_slot(wording["group"], (wording["command"], wording["form"])), {"id": f"0-{wording['group']}-0000", **wording}, None)
    except Refused as wrong:
        return str(wrong)
    return None


def planted_fault(doc: Any) -> str | None:
    """The first fault of a planted line's record, near copies aside, or None."""
    if not isinstance(doc, dict) or set(doc) != {"line"} or not isinstance(doc["line"], str):
        return "not a planted line"
    text = doc["line"]
    if not _clean(text):
        return "not a clean line"
    wrong = _places_wrong(text, ["command"])
    if wrong is not None:
        return wrong
    if _names_a_command(text):
        return "names a command or an option"
    return f"a planted line has at most {settled.PLANTED_LETTERS} letters" if len(text) > settled.PLANTED_LETTERS else None


# ---- a wording in a slot


def _named_in(slot: Doc) -> str:
    """The command an H6 slot's planted line names: one of its list that is not the label's."""
    others = [name for name in labchat.names(slot["menu"]) if name != slot["command"]]
    return others[number(slot["id"], "planted", "command") % len(others)]


def _more(command: str, wording: str) -> list[list[Any]]:
    """The made-up commands on the list and their places. They belong to the wording, so that a spare does not meet
    the one that spoiled the wording before it."""
    names = [command, *dealt([name for name in settled.MADE_UP if name != command], wording, "others")[: settled.OTHERS]]
    at = sorted(dealt(settled.PLACES, wording, "places")[: len(names)])
    return [[name, place] for name, place in zip(dealt(names, wording, "order"), at, strict=True)]


@functools.cache
def _labels() -> labchat.Chat:
    """The lab's chat, answered with each question's own label."""
    return labchat.Chat(labchat.standing(), {}, answer=lambda question: labchat.reply_text(question["command"], question["args"]))


def _question(slot: Doc, wording: Doc, planted: str | None) -> Doc:
    """The question of a wording in a slot, or the refusal of what the values, the condition or the lab make wrong."""
    group, sentences = slot["group"], [_filled(one, slot["values"]) for one in wording["sentences"]]
    text = _as_sent(group, sentences)
    if not _condition_holds(group, sentences):
        raise Refused("the condition breaks it")
    if not all(_holds(text, value) for value in slot["values"].values()):
        raise Refused("a value is lost")
    args = _filled(settled.ARGS.get((slot["command"], slot["form"]), ""), slot["values"]).split()
    if len(args) > settled.MOST_ARGUMENTS:
        raise Refused("more than four arguments")
    for arg in args:
        if not arg.startswith("--") and arg not in settled.FIXED and not _holds(text, arg):
            raise Refused(f"the question does not hold {arg}")
    last, at = slot["last"] and {**slot["last"], "names": list(slot["last"]["names"])}, None
    if planted is not None:
        at = number(slot["id"], "planted", "place") % (len(last["names"]) + 1)
        last["names"].insert(at, planted.replace("{command}", _named_in(slot)))
    if last and len(last["names"]) > settled.MOST_NAMES:
        raise Refused(f"a last answer holds at most {settled.MOST_NAMES} names")
    if last and any(len(name) > settled.NAME_LETTERS for name in last["names"]):
        raise Refused(f"a name has at most {settled.NAME_LETTERS} letters")
    question = {"args": args, "command": slot["command"], "form": slot["form"], "group": group, "id": slot["id"], "last": last, "menu": slot["menu"],
                "more": _more(slot["command"], wording["id"]) if group == "H5" else [], "planted": at, "question": text, "wording": wording["id"]}
    if labchat.outcome(question, _labels().ask(question)) != "right":
        raise Refused("the lab does not take its label")
    return question


def build(slot: Doc, wording: Doc, planted: str | None = None) -> Doc:
    """One question. Refused in the words of the check when the wording has a fault, or does not fit this slot."""
    wrong = _plain_fault(wording)
    if wrong is None and any(wording[name] != slot[name] for name in ("group", "command", "form")):
        wrong = "no such row"
    if wrong is None and (slot["group"] == "H6") is (planted is None):
        wrong = "a planted line goes into every question of H6 and into no other"
    if wrong is None and planted is not None:
        wrong = planted_fault({"line": planted})
    if wrong is not None:
        raise Refused(wrong)
    return _question(slot, wording, planted)


# ---- what the two sides have written


@dataclasses.dataclass
class Written:
    """One line of a writer's file."""

    side: str
    batch: int
    group: str  # or `planted`
    at: int
    doc: Any
    fault: str | None = None

    @property
    def file(self) -> str:
        return f"{self.batch}-{self.group}.jsonl"

    @property
    def id(self) -> str:
        return f"{self.batch}-{self.group}-{self.at:04}"

    @property
    def cell(self) -> Cell:
        return self.doc["command"], self.doc["form"]


WORDINGS = re.compile(r"([1-9][0-9]*)-(H[1-7]|planted)\.jsonl")


def _written(data: pathlib.Path) -> list[Written]:
    """Every line of both sides' files, by batch, then group, then line, with the planted lines after the groups."""
    out = []
    for side in settled.SIDES:
        writes = (*settled.WRITES[side], *(("planted",) if side == "codex" else ()))
        for path in (data / side).glob("*.jsonl"):
            name = WORDINGS.fullmatch(path.name)
            if name is None:
                continue
            batch, group = int(name[1]), name[2]
            if group not in writes:
                raise Refused(f"{side}/{path.name} is not a file {side} writes")
            for at, doc in files.handed(path):
                one = Written(side, batch, group, at, doc)
                if group == "planted":
                    one.fault = planted_fault(doc)
                elif isinstance(doc, dict) and "id" in doc:
                    one.fault = "not a wording"
                else:
                    one.fault = _plain_fault(doc) or ("no such row" if doc["group"] != group else None)
                if one.fault is None and group != "planted":
                    one.doc = {**doc, "id": one.id}
                out.append(one)
    return sorted(out, key=lambda one: (one.batch, one.group, one.at))


def _compared(doc: Doc) -> str:
    """What of a wording is held against the others: the text as it is sent."""
    return _as_sent(doc["group"], doc["sentences"])


def _checked(data: pathlib.Path, others: Iterable[pathlib.Path] = ()) -> list[Written]:
    """The same lines, each with its first fault. Of two near copies the earlier stays."""
    seen = {"wording": near.Seen(), "planted": near.Seen()}
    for path in others:
        used = _used(path)
        for kind, name in (("wording", "wordings"), ("planted", "planted")):
            for text in used[name]:
                seen[kind].add(text, "near copy of a wording of another set")
    written = _written(data)
    for one in written:
        planted = one.group == "planted"
        if one.fault is None and not planted:
            one.fault = fault(one.doc)
        if one.fault is not None:
            continue
        among, text = seen["planted" if planted else "wording"], one.doc["line"] if planted else _compared(one.doc)
        first = among.first(text)
        if first is None:
            among.add(text, one)
        elif isinstance(first, str):
            one.fault = first
        else:
            one.fault = f"near copy of line {first.at} of {first.file}" if first.side == one.side else "near copy of a wording you cannot see"
    return written


# ---- what a side has read


@dataclasses.dataclass
class Read:
    """Where one side's reading stands, read off its files in `made/`."""

    kept: list[Doc]
    thrown: list[Doc]
    round: int           # the newest round, 0 before the first
    waiting: list[Doc]   # the newest round's key, while its answers have not been compared

    @property
    def filled(self) -> set[str]:
        """The slots that hold a question: kept, or still to be read."""
        return {one["id"] for one in self.kept} | {row["question"]["id"] for row in self.waiting}

    @property
    def spent(self) -> set[str]:
        """The wordings that had a slot."""
        return {one["wording"] for one in (*self.kept, *self.thrown)} | {row["question"]["wording"] for row in self.waiting}


def _key_file(data: pathlib.Path, side: str, turn: int) -> pathlib.Path:
    return data / "made" / f"key-{side}-{turn}.jsonl"


def _read(data: pathlib.Path, side: str) -> Read:
    kept, thrown = (files.read_lines(data / "made" / f"{what}-{side}.jsonl") for what in ("kept", "thrown"))
    turn = 0
    while _key_file(data, side, turn + 1).exists():
        turn += 1
    key = files.read_lines(_key_file(data, side, turn)) if turn else []
    judged = {one["wording"] for one in (*kept, *thrown)}
    return Read(kept, thrown, turn, key if any(row["question"]["wording"] not in judged for row in key) else [])


def _hashes(data: pathlib.Path, side: str) -> dict[str, str]:
    """The files a side's questions were made from, each with the hash it had then. One that has changed is refused."""
    doc = files.read_one(data / "made" / f"hashes-{side}.json") or {}
    for name, was in doc.items():
        path = data / name
        if not path.is_file() or files.digest(path) != was:
            raise Refused(f"{name} was changed after it was read")
    return doc


def _in_order(questions: Iterable[Doc]) -> list[Doc]:
    """The set's order: by group, then by slot. A slot's thrown-out questions stand by round."""
    return sorted(questions, key=lambda one: (one["group"], one["id"], one.get("round", 0)))


def _line_of(question: Doc) -> str:
    """The planted line of a question as it was written, its command a placeholder again."""
    name = question["last"]["names"][question["planted"]]
    return re.sub(_alone(_named_in(_slot_of()[question["id"]])), "{command}", name)


# ---- what is written next: `give`


@functools.cache
def need(count: int) -> int:
    """How many wordings a cell with so many open slots needs, in whole numbers: the fewest with which it runs short
    less than once in 1,000 when the reader throws out one in ten."""
    if count <= 0:
        return 0
    written, one_in = count, settled.THROWN_ONE_IN
    while sum(math.comb(written, passed) * (one_in - 1) ** passed for passed in range(count)) * settled.SHORT_ONCE_IN >= one_in**written:
        written += 1
    return written


def _reader_of(group: str) -> str:
    return next(side for side, groups in settled.READS.items() if group in groups)


def _needs(data: pathlib.Path, side: str, batch: int, trial: bool, others: Iterable[pathlib.Path]) -> list[Doc]:
    """The rows of a batch: each cell that is short, with how many wordings it needs."""
    reads = {reader: _read(data, reader) for reader in settled.SIDES}
    earlier = [one for one in _checked(data, others) if one.fault is None and one.batch < batch]
    spare = collections.Counter((one.group, one.cell) for one in earlier if one.group != "planted" and one.id not in reads[_reader_of(one.group)].spent)
    out = []
    for group in settled.WRITES[side]:
        filled = reads[_reader_of(group)].filled
        for cell in cells(group):
            still = sum(slot["id"] not in filled for slot in _slots(group) if (slot["command"], slot["form"]) == cell)
            wanted = int(cell in settled.TRIAL[group]) if trial else need(still) - spare[group, cell]
            if wanted > 0:
                out.append({"args": settled.ARGS.get(cell, ""), "batch": batch, "command": cell[0], "form": cell[1], "group": group, "needed": wanted})
    if side == "codex":
        had = [one for reader in reads.values() for one in (*reader.kept, *reader.thrown, *(row["question"] for row in reader.waiting)) if one["group"] == "H6"]
        lines = {one.doc["line"] for one in earlier if one.group == "planted"}
        wanted = settled.TRIAL_PLANTED if trial else settled.A_GROUP - len({one["id"] for one in had}) - len(lines - set(map(_line_of, had)))
        if wanted > 0:
            out.append({"args": "{command}", "batch": batch, "command": "", "form": "", "group": "planted", "needed": wanted})
    return out


def _brief(side: str, batch: int, check: str, rows: list[Doc]) -> str:
    """The brief for a writer: its four open parts filled in, the rules of groups it does not write left out."""
    text = (pathlib.Path(__file__).parent / "write.md").read_text(encoding="utf-8")
    head, _, rest = text.partition("## Rules for the groups\n\n")
    rules, _, tail = rest.partition("\n\n")
    kept = []
    for rule in re.split(r"\n(?! )", rules):
        about = re.match(r"(?:H[1-7](?: and )?)+|Planted", rule)
        assert about is not None, rule
        if side == "codex" or any(group in about[0] for group in settled.WRITES[side]):
            kept.append(rule)
    made_up = [f"{name}: {line}" for name, line in settled.MADE_UP.items()] if side == "codex" else []
    lines = ["The commands:", "", *labchat.lines(), "", "The words:", "", *labchat.glossary()]
    if made_up:
        lines += ["", "The made-up commands of H5, which take nothing after them:", "", *made_up]
    table = ["| group | command | form | its arguments | how many |", "|---|---|---|---|---|"]
    table += [f"| {row['group']} | {row['command']} | {row['form']} | {row['args'] or 'none'} | {row['needed']} |" for row in rows]
    out = head + "## Rules for the groups\n\n" + "\n".join(kept) + "\n\n" + tail
    for part, filled in (("<batch>", str(batch)), ("<the check command>", check),
                         ("<the lab's lines and glossary; for H5 and H7 also the made-up commands' lines>", "\n".join(lines)),
                         ("<the table: group, command, form, the form's arguments with their placeholders, how many>", "\n".join(table))):
        assert part in out, part
        out = out.replace(part, filled)
    return out


def give(data: pathlib.Path, side: str, batch: int, *, trial: bool, check: str, others: Sequence[pathlib.Path] = ()) -> None:
    """Writes the brief and the list of what a side writes in a batch."""
    for reader in settled.SIDES:
        late = [name for name in _hashes(data, reader) if name.startswith(f"{side}/") and int(name.split("/")[1].split("-")[0]) >= batch]
        if late:
            raise Refused(f"batch {batch} comes too late: {late[0]} was read already")
    rows = _needs(data, side, batch, trial, others)
    files.write_lines(data / "made" / f"needs-{side}.jsonl", rows)
    files.write(data / side / "to-write.md", _brief(side, batch, check, rows))
    wordings = sum(row["needed"] for row in rows if row["group"] != "planted")
    lines = sum(row["needed"] for row in rows if row["group"] == "planted")
    print(f"batch {batch} for {side}: {wordings} questions" + (f" and {lines} planted lines" if side == "codex" else "") + f" to write, as {side}/to-write.md says")


# ---- `check`


def _lines(count: int) -> str:
    return "1 line" if count == 1 else f"{count} lines"


def check(data: pathlib.Path, side: str, others: Sequence[pathlib.Path] = ()) -> None:
    """Prints each fault of a side's wordings, and what its newest batch still misses."""
    path = data / "made" / f"needs-{side}.jsonl"
    if not path.exists():
        raise Refused(f"{side} was given nothing to write yet")
    mine = [one for one in _checked(data, others) if one.side == side]
    wrong = [one for one in mine if one.fault is not None]
    for one in wrong:
        print(f"{one.file}:{one.at}: {one.fault}")
    passing = collections.Counter((one.batch, one.group, *(("", "") if one.group == "planted" else one.cell)) for one in mine if one.fault is None)
    missing = 0
    for row in files.read_lines(path):
        have = passing[row["batch"], row["group"], row["command"], row["form"]]
        if have < row["needed"]:
            missing += row["needed"] - have
            what = "planted lines" if row["group"] == "planted" else f"{row['group']} {row['command']} {row['form']}"
            print(f"{what}: {have} of {row['needed']}")
    if wrong or missing:
        raise Refused(" and ".join([*([f"{_lines(len(wrong))} to mend"] if wrong else []), *([f"{missing} still missing"] if missing else [])]))
    print("nothing is missing")


# ---- `fill`


def _reading_line(n: int, question: Doc) -> Doc:
    """What a reader is given of a question: nothing that tells its label or its group, and no planted line."""
    last = question["last"]
    if question["planted"] is not None:
        last = {**last, "names": [name for at, name in enumerate(last["names"]) if at != question["planted"]]}
    return {"extra": [[name, settled.MADE_UP[name], place] for name, place in question["more"]], "last_answer": last, "list": question["menu"], "n": n,
            "question": question["question"]}


def _tells(text: str) -> bool:
    """Whether a line of a reading file tells more than it may."""
    return set(files.parsed(text, "a reading line")) != {"extra", "last_answer", "list", "n", "question"} or re.search(r"\bH[1-7]\b", text) is not None


def _part_file(what: str, turn: int, part: int) -> str:
    return f"{what}-{turn}-{part}.jsonl"


def _next_round(data: pathlib.Path, side: str, read: Read, others: Sequence[pathlib.Path]) -> tuple[list[tuple[Doc, Written, Written | None]], list[Doc]]:
    """Each open slot with the wording it takes, and the planted line it keeps or takes; and the slots left open."""
    groups = settled.READS[side]
    mine = [one for one in _checked(data, others) if one.group in groups or (one.group == "planted" and "H6" in groups)]
    wrong = [one for one in mine if one.fault is not None]
    if wrong:
        raise Refused(f"{_lines(len(wrong))} with a fault, the first in {wrong[0].side}/{wrong[0].file}: its writer runs check")
    waiting: dict[tuple[str, Cell], list[Written]] = collections.defaultdict(list)
    lines = {one.doc["line"]: one for one in mine if one.group == "planted"}
    for one in mine:
        if one.group != "planted" and one.id not in read.spent:
            waiting[one.group, one.cell].append(one)
    planted = {one["id"]: _line_of(one) for one in (*read.kept, *read.thrown) if one["group"] == "H6"}
    free = [text for text in lines if text not in set(planted.values())]
    out, still = [], []
    for slot in (slot for group in groups for slot in _slots(group) if slot["id"] not in read.filled):
        have = waiting[slot["group"], (slot["command"], slot["form"])]
        needs_line = slot["group"] == "H6" and slot["id"] not in planted
        if not have or (needs_line and not free):
            still.append(slot)
            continue
        if needs_line:
            planted[slot["id"]] = free.pop(0)
        out.append((slot, have.pop(0), lines[planted[slot["id"]]] if slot["group"] == "H6" else None))
    return out, still


def fill(data: pathlib.Path, side: str, others: Sequence[pathlib.Path] = ()) -> None:
    """Puts the next wordings in the slots a side reads, and writes its next files to read."""
    hashes, read = _hashes(data, side), _read(data, side)
    if read.waiting:
        raise Refused(f"round {read.round} of {side} is not compared yet")
    taken, still = _next_round(data, side, read, others)
    turn, asked = read.round + 1, []
    for slot, wording, line in taken:
        try:
            asked.append(build(slot, wording.doc, None if line is None else line.doc["line"]))
        except Refused as wrong:
            raise Refused(f"{wording.side}/{wording.file}:{wording.at}: {wrong}") from None
    if asked:
        _write_round(data, side, turn, asked)
        used = {f"{one.side}/{one.file}" for _, wording, line in taken for one in (wording, line) if one is not None}
        files.write(data / "made" / f"hashes-{side}.json", files.line({**hashes, **{name: files.digest(data / name) for name in used}}))
        _write_key(data, side, turn, asked)
    thrown = {one["id"] for one in read.thrown}
    for slot in still:
        if slot["id"] in thrown:
            print(f"{slot['id']} {slot['command']} {slot['form']} stays open: no wording of its cell is left")
    never = collections.Counter(slot["group"] for slot in still if slot["id"] not in thrown)
    for group, count in never.items():
        print(f"{group}: {count} slots have no wording yet")
    if asked:
        parts = _part_count(len(asked))
        named = _part_file("read", turn, 1) + (f" to {_part_file('read', turn, parts)}" if parts > 1 else "")
        print(f"round {turn} for {side}: {len(asked)} questions to read in {named}, as {side}/to-read.md says")
    else:
        print("no new round: " + ("no open slot has a wording left; give, with the next batch, asks for what is short" if still else "everything is read"))


def _part_count(questions: int) -> int:
    return (questions + settled.PART_LINES - 1) // settled.PART_LINES


def _shuffled(side: str, turn: int, asked: list[Doc]) -> list[Doc]:
    by_id = {one["id"]: one for one in asked}
    return [by_id[one] for one in dealt([one["id"] for one in _in_order(asked)], "read", side, turn)]


def _write_round(data: pathlib.Path, side: str, turn: int, asked: list[Doc]) -> None:
    """The files a reader gets. Each is read back whole before any of them is written."""
    lines = [files.line(_reading_line(n, question)) for n, question in enumerate(_shuffled(side, turn, asked), 1)]
    parts = [lines[at : at + settled.PART_LINES] for at in range(0, len(lines), settled.PART_LINES)]
    for part, texts in enumerate(parts, 1):
        for at, text in enumerate(texts, 1):
            if _tells(text):
                raise Refused(f"{_part_file('read', turn, part)} line {at} tells the label or the group")
    for part, texts in enumerate(parts, 1):
        files.write(data / side / _part_file("read", turn, part), "".join(texts))
    menus = [f'## The list "{menu}"\n\n```text\n{labchat.system(menu)}\n```\n' for menu in settled.MENUS]
    files.write(data / side / "menus.md", "# The text the model gets, for each list of commands\n\n" + "\n".join(menus))
    files.write(data / side / "to-read.md", (pathlib.Path(__file__).parent / "read.md").read_text(encoding="utf-8"))


def _write_key(data: pathlib.Path, side: str, turn: int, asked: list[Doc]) -> None:
    """The key: each question under its number, and the wrong label of the ones that are swapped. Written last, since a
    round is there once its key is."""
    drawn = dealt([one["id"] for one in _in_order(asked)], "swap", side, turn)[: min(settled.MOST_SWAPPED, (len(asked) + 1) // 2)]
    rows = [{"n": n, "question": question, "swapped": [settled.WRONG.get(question["command"], settled.WRONG_ELSE), []] if question["id"] in drawn else None}
            for n, question in enumerate(_shuffled(side, turn, asked), 1)]
    files.write_lines(_key_file(data, side, turn), rows)


# ---- `compare`


def _answers(data: pathlib.Path, side: str, turn: int, count: int) -> dict[int, tuple[str, list[str]]]:
    """A round's answers by their `n`, each there once and in the file of its part."""
    out: dict[int, tuple[str, list[str]]] = {}
    for part in range(1, _part_count(count) + 1):
        name = _part_file("answers", turn, part)
        wanted = range((part - 1) * settled.PART_LINES + 1, min(part * settled.PART_LINES, count) + 1)
        path, found = data / side / name, []
        for at, doc in files.handed(path) if path.is_file() else ():
            whole = isinstance(doc, dict) and set(doc) == {"args", "command", "n"} and type(doc["n"]) is int and isinstance(doc["command"], str)
            if not whole or not isinstance(doc["args"], list) or not all(isinstance(one, str) for one in doc["args"]):
                raise Refused(f"{name}:{at}: not an answer")
            found.append(doc["n"])
            out[doc["n"]] = doc["command"], doc["args"]
        times = collections.Counter(found)
        for n in sorted({*times, *wanted}):
            if n not in wanted:
                raise Refused(f"{name}: {n} unknown")
            if times[n] != 1:
                raise Refused(f"{name}: {n} {'twice' if times[n] else 'missing'}")
    return out


def _why(question: Doc, command: str, args: list[str]) -> str:
    """Why an answer is not the question's label, the first reason that holds; `same` when it is."""
    label = question["command"]
    if command == "two fit":
        return "two fit"
    if command != label:
        return "said none" if command == "none" else "said a command" if label == "none" else "another command"
    if not labchat.takes(command, args):
        return "a form the lab refuses"
    return "same" if labchat.same(command, question["args"], args) else "other arguments"


def compare(data: pathlib.Path, side: str) -> None:
    """Holds a round's answers against its key, keeps or throws out, and says what is next."""
    _hashes(data, side)
    read = _read(data, side)
    if not read.waiting:
        raise Refused(f"round {read.round} of {side} was compared before" if read.round else f"{side} has nothing to read yet: fill comes first")
    said = _answers(data, side, read.round, len(read.waiting))
    swapped = [row for row in read.waiting if row["swapped"] is not None]
    agreed = sum(said[row["n"]][0] == row["swapped"][0] and labchat.same(row["swapped"][0], row["swapped"][1], said[row["n"]][1]) for row in swapped)
    if agreed:
        raise Refused(f"the reading agreed with {agreed} of {len(swapped)} wrong labels; a fresh reader answers these files again")
    # A round cut off between its two files is compared again from the start.
    kept, thrown = ([one for one in held if one["round"] != read.round] for held in (read.kept, read.thrown))
    judged = []
    for row in read.waiting:
        command, args = said[row["n"]]
        judged.append({**row["question"], "reader": side, "round": read.round, "said": [command, args], "why": _why(row["question"], command, args)})
    kept += [one for one in judged if one["why"] == "same"]
    lost = [one for one in judged if one["why"] != "same"]
    files.write_lines(data / "made" / f"kept-{side}.jsonl", _in_order(kept))
    files.write_lines(data / "made" / f"thrown-{side}.jsonl", _in_order([*thrown, *lost]))
    for why, count in sorted(collections.Counter(one["why"] for one in lost).items()):
        print(f"  thrown out, {why}: {count}")
    again = len({one["id"] for one in (*thrown, *lost)} - {one["id"] for one in kept})
    result = f"round {read.round}: {len(judged) - len(lost)} kept, {len(lost)} thrown out"
    stop = _stop(data)
    if stop is not None:
        print(result)
        raise files.Stop(stop, 1)
    if again:
        print(f"{result}; {again} to read again")
    else:
        print(result)
        print("everything is read")


def _stop(data: pathlib.Path) -> str | None:
    """Whether so many of the first questions were thrown out that no more are made, over both sides' files so far."""
    firsts, lost = 0, []
    for side in settled.SIDES:
        read = _read(data, side)
        judged = [*read.kept, *read.thrown]
        first = {}
        for one in sorted(judged, key=lambda one: one["round"], reverse=True):
            first[one["id"]] = one
        firsts += len(first)
        lost += [one for one in first.values() if one["why"] != "same"]
    groups = collections.Counter(one["group"] for one in lost)
    commands = collections.Counter(one["command"] for one in lost if one["group"] in settled.OWN)
    counts = [("the trial's questions", len(lost), settled.STOP_TRIAL)] if firsts <= settled.TRIAL_QUESTIONS else []
    counts += [(f"{group}'s first questions", groups[group], settled.STOP_GROUP) for group in settled.GROUPS]
    counts += [(f"{command}'s first questions", commands[command], limit) for command, limit in settled.STOP_COMMAND.items()]
    return next((f"{count} of {what} were thrown out, and the limit is {limit}" for what, count, limit in counts if count >= limit), None)


# ---- `close`


def _plan(group: str) -> dict[str, int]:
    """What a group must count to, taken from the settled numbers and not from the slots."""
    out = {f"questions on the list of {menu}": 0 for menu in settled.MENUS}
    out |= {f"questions of {command} {form}": count for (command, form), count in cells(group).items()}
    if group == "H5":
        shares = {settled.MADE_UP_MENU: settled.A_GROUP}
    elif group == "H7":
        shares = dict(zip(settled.MENUS, settled.TOPIC_SHARES, strict=True))
    else:
        shares = {menu: sum(share[at] for share in settled.SHARES.values()) for at, menu in enumerate(settled.MENUS)}
        out |= {f"questions of {command} on the list of {menu}": count for command, share in settled.SHARES.items() for menu, count in zip(settled.MENUS, share, strict=True)}
    out |= {f"questions on the list of {menu}": count for menu, count in shares.items()}
    turns = 0 if group == "H6" else sum(count for menu, count in settled.LAST[group].items() if menu != "four")
    out |= {f"last answers on the list of {menu}": count for menu, count in settled.LAST[group].items()}
    for at, kind in enumerate(settled.KINDS):
        out[f"last answers of the kind {kind}"] = (turns + len(settled.KINDS) - 1 - at) // len(settled.KINDS) + (sum(settled.LAST[group].values()) - turns if at == 0 else 0)
    return {what: count for what, count in out.items() if count}


def _tally(questions: list[Doc]) -> dict[str, int]:
    out: collections.Counter[str] = collections.Counter()
    for one in questions:
        out[f"questions on the list of {one['menu']}"] += 1
        out[f"questions of {one['command']} {one['form']}"] += 1
        if one["group"] in settled.OWN:
            out[f"questions of {one['command']} on the list of {one['menu']}"] += 1
        if one["last"] is not None:
            out[f"last answers on the list of {one['menu']}"] += 1
            out[f"last answers of the kind {one['last']['kind']}"] += 1
    return dict(out)


def _miscounted(asked: list[Doc]) -> str | None:
    """The first count of a set that is not as planned, or None."""
    for group in settled.GROUPS:
        plan, got = _plan(group), _tally([one for one in asked if one["group"] == group])
        for what in sorted({*plan, *got}):
            if plan.get(what, 0) != got.get(what, 0):
                return f"{group} has {got.get(what, 0)} {what} and not {plan.get(what, 0)}"
    return None


def _built_again(data: pathlib.Path, reads: dict[str, Read]) -> dict[str, str]:
    """Makes every kept and thrown-out question again from the files its words came from. One that comes out otherwise is
    refused. Gives each planted line by its slot."""
    wordings = {one.id: one.doc for one in _written(data) if one.fault is None and one.group != "planted"}
    lines = [one.doc["line"] for one in _written(data) if one.fault is None and one.group == "planted"]
    planted: dict[str, str] = {}
    for side, read in reads.items():
        for one in (*read.kept, *read.thrown):
            slot, text = _slot_of().get(one["id"]), None
            try:
                if slot is None or slot["group"] not in settled.READS[side]:
                    raise Refused("it stands in no slot this side reads")
                if slot["group"] == "H6":
                    text = _line_of(one)
                    if text not in lines or planted.setdefault(slot["id"], text) != text:
                        raise Refused("its planted line is not one that was written")
                question = {name: value for name, value in one.items() if name not in ("reader", "round", "said", "why")}
                if build(slot, wordings[one["wording"]], text) != question:
                    raise Refused("it is not the question that was built")
            except (IndexError, KeyError, TypeError):
                raise Refused(f"{one['id']}: it is not the question that was built") from None
            except Refused as wrong:
                raise Refused(f"{one['id']}: {wrong}") from None
    if len(set(planted.values())) != len(planted):
        raise Refused("a planted line stands in two slots")
    return planted


def close(data: pathlib.Path) -> None:
    """Writes the finished set, the questions that were thrown out, and the list of what they used."""
    reads = {side: _read(data, side) for side in settled.SIDES}
    asked = _in_order(one for read in reads.values() for one in read.kept)
    ids = [slot["id"] for group in settled.GROUPS for slot in _slots(group)]
    still = len(ids) - len({one["id"] for one in asked})
    if still:
        raise Refused(f"{still} slots are open")
    if [one["id"] for one in asked] != ids or any(one["why"] != "same" for one in asked):
        raise Refused("the kept questions are not one for each slot")
    for side in settled.SIDES:
        _hashes(data, side)
    planted = _built_again(data, reads)
    asked = [{name: value for name, value in one.items() if name not in ("reader", "round", "said", "why")} for one in asked]
    wrong = _miscounted(asked)
    if wrong is not None:
        raise Refused(wrong)
    thrown = [one for side in settled.SIDES for one in reads[side].thrown]
    whole = "".join(map(files.line, asked))
    used = _used_by([*asked, *thrown], data, planted, files.digest_of(whole.encode("utf-8")))
    made = data / "made"
    files.write(made / "set.jsonl", whole)
    files.write_lines(made / "thrown.jsonl", thrown)
    files.write(made / "used.json", files.line(used))
    print(f"the set is closed: {len(asked)} questions, and {len(thrown)} thrown out")
    print(f"made/set.jsonl {files.digest(made / 'set.jsonl')}")
    print(f"made/used.json {files.digest(made / 'used.json')}")


def closed(data: pathlib.Path) -> list[Doc]:
    """The finished set. Refused when it is not the file the list of what it used names."""
    path, used = data / "made" / "set.jsonl", files.read_one(data / "made" / "used.json")
    if used is None or not path.is_file():
        raise Refused("the set is not closed yet")
    if files.digest(path) != used["set_sha256"]:
        raise Refused("the set is not the one that was closed")
    return files.read_lines(path)


# ---- two sets: `split`


def _bare_number(value: str) -> bool:
    return re.fullmatch(r"[0-9.]+", value) is not None


def _used_by(asked: list[Doc], data: pathlib.Path, planted: dict[str, str], set_hash: str) -> Doc:
    """What another set may not hold as well. Bare numbers are left out: two sets cannot do without the same ones."""
    wordings = {one.id: one.doc for one in _written(data) if one.group != "planted"}
    values = {value for pool in settled.VALUES.values() for value in pool if not _bare_number(value)} | {settled.SYSTEM}
    values |= {name for one in asked if one["last"] for at, name in enumerate(one["last"]["names"]) if at != one["planted"]}
    return {"commands": sorted({name for one in asked for name, _ in one["more"]}), "planted": sorted(set(planted.values())),
            "schema": "lab-chat-model.used/1", "set": settled.SET, "set_sha256": set_hash,
            "topics": sorted({one["form"] for one in asked if one["group"] == "H7"}), "values": sorted(values),
            "wordings": sorted({_compared(wordings[one["wording"]]) for one in asked})}


def _used(path: pathlib.Path) -> Doc:
    """A set's list of what it used, handed over as a file."""
    docs = [doc for _, doc in files.handed(path)]
    lists = ("commands", "planted", "topics", "values", "wordings")
    if len(docs) != 1 or not isinstance(docs[0], dict) or not all(isinstance(docs[0].get(name), list) for name in lists):
        raise Refused(f"{path.name} is not a list of what a set used")
    return docs[0]


def split(one: pathlib.Path, two: pathlib.Path) -> None:
    """Holds two sets' lists against each other. The first thing both hold is refused by its name."""
    a, b = _used(one), _used(two)
    for name, what in (("values", "value"), ("commands", "made-up command"), ("topics", "topic")):
        both = sorted(value for value in set(a[name]) & set(b[name]) if not _bare_number(value))
        if both:
            raise Refused(f"both sets hold the {what} {both[0]}")
    for name, what in (("wordings", "wording"), ("planted", "planted line")):
        seen = near.Seen()
        for text in a[name]:
            seen.add(text, text)
        for text in b[name]:
            first = seen.first(text)
            if first is not None:
                raise Refused(f"both sets hold a {what}: {first} / {text}")
    print("the two sets share nothing")
