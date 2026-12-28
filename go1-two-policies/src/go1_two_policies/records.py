"""How every file of this folder is written and read: canonical JSON, hashes, forms, and the rollout file.

A JSON file is written with sorted keys, two spaces, plain ASCII and one last newline, so the same
values give the same bytes on every computer. A hash is always sha256 in lower-case hex. A rollout
file is comma-separated text stored with gzip; its hash is of the text, never of the stored bytes,
which differ between versions of zlib.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import struct
from pathlib import Path

from . import settled

# ---------------------------------------------------------------- bytes and hashes


def text(value) -> str:
    """A JSON file's whole text. A number that is not finite is refused."""
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n"


def sha256(data: bytes | str) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def file_sha256(path: Path) -> str | None:
    """The hash of a file's bytes, or None where there is no such file."""
    path = Path(path)
    return sha256(path.read_bytes()) if path.is_file() else None


CODE_ROOTS = ("src", "pyproject.toml", "requirements-gpu.in", "august-packages.txt")


def code_files(folder: Path) -> list[str]:
    """The code files of the example's folder, as paths with `/`, in byte order."""
    folder, found = Path(folder), []
    for root in CODE_ROOTS:
        at = folder / root
        if at.is_file():
            found.append(root)
        elif at.is_dir():
            found += [p.relative_to(folder).as_posix() for p in at.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return sorted(found, key=lambda p: p.encode())


def listed_sha256(folder: Path, paths) -> str:
    """The hash of a list of files: one line `<sha256>  <path>` each, in byte order of the path.

    Those lines are what `sha256sum` prints, so the hash can be worked out without this package."""
    folder = Path(folder)
    return sha256("".join(f"{sha256((folder / p).read_bytes())}  {p}\n" for p in sorted(paths, key=lambda p: p.encode())))


def code_sha256(folder: Path) -> str:
    return listed_sha256(folder, code_files(folder))


def robot_model(folders: dict) -> dict:
    """The robot model's list: every file under its two folders, with its hash, and the hash of the list.

    `folders` names where `unitree_go1` and `xmls` lie on this computer; the paths listed start with those two names."""
    listed = []
    for name in sorted(folders):
        root = Path(folders[name])
        listed += [{"path": f"{name}/{p.relative_to(root).as_posix()}", "sha256": sha256(p.read_bytes())}
                   for p in root.rglob("*") if p.is_file()]
    listed.sort(key=lambda f: f["path"].encode())
    return {"format": "go1-two-policies.model/1", "menagerie_commit": settled.MENAGERIE_COMMIT, "files": listed,
            "sha256": sha256("".join(f"{f['sha256']}  {f['path']}\n" for f in listed))}


def start_hash(qpos, qvel) -> str:
    """A rollout's start, told in 16 hex characters: its 19 positions and 18 speeds as 32-bit floats."""
    data = struct.pack("<19f", *(float(v) for v in qpos)) + struct.pack("<18f", *(float(v) for v in qvel))
    return sha256(data)[:16]


# ---------------------------------------------------------------- forms

class WrongForm(ValueError):
    """A file that is not in its form. `file` is its path from the example's folder."""

    def __init__(self, file: str, field: str):
        super().__init__(f"{file} is not in the expected form: {field}.")
        self.file, self.field = file, field


# A form is written with these: a type (str, int, float, bool); a dict of fields, all of which must be
# there and no others; a one-item list for a list of any length; and the small classes below.

class Const:
    def __init__(self, value):
        self.value = value


class OneOf:
    def __init__(self, *values):
        self.values = values


class Hex:
    def __init__(self, length: int):
        self.length = length


class Null:
    """The form inside, or null."""

    def __init__(self, form):
        self.form = form


class ListOf:
    def __init__(self, form, length: int | None = None):
        self.form, self.length = form, length


class Time:
    """A time in UTC, as 2027-01-04T15:00:00Z."""


class Either:
    """One of several forms: the first that fits."""

    def __init__(self, *forms):
        self.forms = forms


SHA = Hex(64)
COMMIT = Hex(40)
_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def _fits(value, form, at: str) -> str | None:
    """The name of the first field that is not in its form, or None."""
    if isinstance(form, dict):
        if not isinstance(value, dict):
            return at or "it is not an object"
        for key in form:
            if key not in value:
                return f"{at}.{key}" if at else key
        for key in value:
            if key not in form:
                return f"{at}.{key}" if at else key
        for key, inner in form.items():
            bad = _fits(value[key], inner, f"{at}.{key}" if at else key)
            if bad:
                return bad
        return None
    if isinstance(form, list):
        form = ListOf(form[0])
    if isinstance(form, ListOf):
        if not isinstance(value, list) or (form.length is not None and len(value) != form.length):
            return at
        for i, one in enumerate(value):
            bad = _fits(one, form.form, f"{at}[{i}]")
            if bad:
                return bad
        return None
    if isinstance(form, Null):
        return None if value is None else _fits(value, form.form, at)
    if isinstance(form, Either):
        return None if any(_fits(value, one, at) is None for one in form.forms) else _fits(value, form.forms[0], at)
    if isinstance(form, Const):
        return None if type(value) is type(form.value) and value == form.value else at
    if isinstance(form, OneOf):
        return None if any(type(value) is type(v) and value == v for v in form.values) else at
    if isinstance(form, Hex):
        return None if isinstance(value, str) and len(value) == form.length and not set(value) - set("0123456789abcdef") else at
    if isinstance(form, Time) or form is Time:
        return None if isinstance(value, str) and _TIME.fullmatch(value) else at
    if form is str:
        return None if isinstance(value, str) else at
    if form is bool:
        return None if isinstance(value, bool) else at
    if form is int:
        return None if isinstance(value, int) and not isinstance(value, bool) else at
    if form is float:
        return None if isinstance(value, (int, float)) and not isinstance(value, bool) else at
    raise TypeError(f"not a form: {form!r}")


def _no_key_twice(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(key)
        out[key] = value
    return out


def _not_a_number(name):
    raise ValueError(name)


def parse(data: bytes | str, form, file: str):
    """The value of a JSON file's bytes, held to its form. `file` is the path the refusal names."""
    try:
        value = json.loads(data.decode() if isinstance(data, bytes) else data, object_pairs_hook=_no_key_twice, parse_constant=_not_a_number)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise WrongForm(file, "it is not JSON") from None
    bad = _fits(value, form, "")
    if bad:
        raise WrongForm(file, bad)
    return value


def read(folder: Path, file: str, form):
    """A JSON file of the example's folder, held to its form. A file that is not there is refused the same way."""
    at = Path(folder) / file
    if not at.is_file():
        raise WrongForm(file, "it is not there")
    return parse(at.read_bytes(), form, file)


_POLICY = {"file": str, "sha256": SHA}
_CHECK = {"name": str, "passed": bool, "plant_failed": bool}

POLICIES = {"format": Const("go1-two-policies.policies/1"),
            **{v: {"file": Const(f"policies/{v}.f32"), "sha256": SHA, "original": str, "original_sha256": SHA, "original_bytes": int}
               for v in ("v0", "v1")}}

MODEL = {"format": Const("go1-two-policies.model/1"), "menagerie_commit": COMMIT, "files": ListOf({"path": str, "sha256": SHA}),
         "sha256": SHA}

LOOK = {"format": Const("go1-two-policies.look/1"), "condition": str, "walked": int, "of": int, "code_commit": COMMIT, "rule_sha256": SHA}

_FALLS = {"published": int, "by_rule": int, "published_not_by_rule": int}
FALLS = {"format": Const("go1-two-policies.falls/1"), "v0": _FALLS, "v1": _FALLS, "passed": bool, "code_commit": COMMIT, "rule_sha256": SHA}

CHECKS = {"format": Const("go1-two-policies.checks/1"), "code_sha256": SHA, "checks": ListOf(_CHECK)}

_SEEDS = {"first": int, "per_condition": int}
_RANGES = {"friction": ListOf(float, 2), "longest_kick_s": Null(float), "most_kick_momentum_m_s": Null(float),
           "forward_m_s": float, "left_m_s": float, "turn_rad_s": float}
CONDITION = {
    "number": int, "label": str, "set": OneOf("held-out", "plain"), "block": OneOf("A", "B", "C", "plain"), "friction": float,
    "push_percent": int, "push_direction_deg": Null(int), "push_start_s": Null(float), "push_length_s": Null(float),
    "push_momentum_m_s": float, "motion": OneOf(*settled.MOTIONS),
    "asked_forward_m_s": float, "asked_left_m_s": float, "asked_turn_rad_s": float,
    "outside_v0": ListOf(OneOf("friction", "push")), "outside_v1": ListOf(OneOf("friction", "push")),
}
CONDITIONS = {
    "format": Const("go1-two-policies.conditions/1"),
    "conditions": ListOf(CONDITION, 49),
    "training_ranges": {"v0": _RANGES, "v1": _RANGES},
    "seeds": {name: _SEEDS for name in settled.SEEDS},
    "salt": str,
    "rule": {name: (int if isinstance(value, int) else float) for name, value in settled.RULE.items()},
    "policies": {"v0": _POLICY, "v1": _POLICY},
    "code": {"commit": COMMIT, "sha256": SHA},
    "lock": {"file": str, "sha256": SHA},
    "robot_model": {"file": str, "sha256": SHA, "menagerie_commit": COMMIT},
    "gpu": str,
    "prove": {"version": str, "method": str, "level": float, "accepted_change": float, "event": str, "second_event": str,
              "counts": str, "direction": str},
    "when_not_a_gain": ListOf(str, 6),
    "setup_check": {
        "conditions": ListOf({"friction": float, "push_percent": int, "cell": int, "v0_falls": int, "v1_falls": int}, 12),
        "v0_band": ListOf(int, 2), "v1_band": ListOf(int, 2), "one_condition_level": float, "one_condition_tests": int,
        "twin_level": float, "repeats_allowed": int,
    },
    "start_1": {
        "checks": ListOf(str, 6),
        "pass_marks": {name: (ListOf(int, 2) if isinstance(value, list) else int if isinstance(value, int) else float)
                       for name, value in settled.PASS_MARKS.items()},
        "result_sha256": SHA, "checks_sha256": SHA,
    },
    "files": {"policies_list_sha256": SHA, "look_sha256": SHA, "falls_sha256": SHA},
}

START_1_RESULT = {"checks": ListOf(_CHECK), "rule_walked": int, "rule_of": int, "passed": bool}
_SETUP_ROW = {"friction": float, "push_percent": int, "v0_now": int, "v0_of": int, "v0_p": float, "v1_now": int, "v1_of": int, "v1_p": float}
SETUP_RESULT = {
    "attempt": OneOf("first", "repeat"),
    "part_1": {"v0_falls": int, "v1_falls": int, "passed": bool},
    "part_2": {"conditions": ListOf(_SETUP_ROW, 12), "passed": bool},
    "part_3": {"word": Null(str), "passed": bool},
    "breakdowns": int, "passed": bool,
}
START_3_RESULT = {"rollouts": int, "breakdowns": int}
_RESULTS = {1: START_1_RESULT, 2: SETUP_RESULT, 3: START_3_RESULT}


def start_form(start: int, *, on_volume: bool = False) -> dict:
    """The form of a start's record. `on_volume` is the part the container leaves, before the launcher adds the rest."""
    first = start == 1
    form = {
        "format": Const("go1-two-policies.start/1"), "start": Const(start), "start_id": str, "started_at": Time, "ended_at": Time,
        "code_commit": COMMIT, "code_sha256": SHA, "settled_sha256": SHA,
        "seal_commit": Const(None) if first else COMMIT, "conditions_sha256": Const(None) if first else SHA,
        "policies": {"v0": _POLICY, "v1": _POLICY}, "lock_sha256": SHA, "robot_model_sha256": SHA,
        "machine": {"gpu": str, "driver": str, "python": str, "image_id": str, "mass_kg": float, "gravity_m_s2": float},
        "seconds": {"load": float, "batches": ListOf(float), "saves": ListOf(float)},
        "batches": ListOf({"number": int, "runs": ListOf(str), "rollouts": int,
                           "rows_sha256": Const(None) if first else SHA, "tracks_sha256": Const(None) if first else SHA}),
    }
    if not on_volume:
        form.update(rollouts_file=Const(None) if first else str, rollouts_sha256=Const(None) if first else SHA)
    if first or not on_volume:
        form["result"] = _RESULTS[start]
    return form


_COUNTED = {"number": int, "v0_events": int, "v0_of": int, "v1_events": int, "v1_of": int, "counts": Null(bool),
            "direction": Null(OneOf("higher", "lower")), "rise_limit": Null(float), "fall_limit": Null(float)}
_READING = {"word": Null(str), "significantly_more": Null(int), "significantly_less": Null(int), "conditions": ListOf(_COUNTED)}
VERDICT = {"format": Const("go1-two-policies.verdict/1"), "rollouts_sha256": SHA, "held_out": _READING, "plain": _READING,
           "falls_only": _READING, "breakdowns": int, "always_failing": ListOf(int), "never_failing": ListOf(int),
           "called_a_gain": bool, "reasons": ListOf(OneOf(1, 2, 3, 4, 5, 6))}


# ---------------------------------------------------------------- the rollout file

HEADER = ("run,condition,repeat,seed,start_hash,fall_step,breakdown_step,lowest_body_m,largest_tilt_deg,distance_m,turn_rad,"
          "drift_m,landings_fr,landings_fl,landings_rr,landings_rl")
COLUMNS = HEADER.split(",")
MEASURED = COLUMNS[5:]              # what the rule measures of one track
_DECIMALS = COLUMNS[7:12]
_COUNTS = COLUMNS[12:]


def six(value) -> str:
    """A measurement with exactly six decimals; nothing for what was not measured; never a signed zero."""
    if value is None:
        return ""
    written = f"{value:.{settled.PLACES}f}"
    return written[1:] if written.startswith("-") and not written.strip("-0.") else written


def rollout_line(run, condition, repeat, seed, start_hash, m) -> str:
    """One rollout's line. `m` holds its measurements by the names of the last eleven columns."""
    whole = lambda v: "" if v is None else str(v)
    return ",".join([str(run), str(condition), str(repeat), str(seed), start_hash, str(m["fall_step"]), str(m["breakdown_step"])]
                    + [six(m[k]) for k in _DECIMALS] + [whole(m[k]) for k in _COUNTS])


def rollouts_text(lines) -> str:
    return "\n".join([HEADER, *lines]) + "\n"


def gz(text_: str) -> bytes:
    """A rollout file as it is stored: gzip at level 9, with no time and no name in it."""
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=out, mtime=0) as f:
        f.write(text_.encode())
    return out.getvalue()


def ungz(data: bytes) -> str:
    return gzip.decompress(data).decode()


_WHOLE = re.compile(r"0|[1-9]\d*")
_SIX = re.compile(r"-?\d+\.\d{6}")
_START = re.compile(r"[0-9a-f]{16}")


class Rollout:
    """One line of a rollout file, read."""

    __slots__ = ("run", "condition", "repeat", "seed", "start_hash", "m")

    def __init__(self, run, condition, repeat, seed, start_hash, m):
        self.run, self.condition, self.repeat, self.seed, self.start_hash, self.m = run, condition, repeat, seed, start_hash, m


def _row(cells: list[str]) -> Rollout:
    """A line's cells as a rollout. Raises ValueError with what is wrong in it."""
    if len(cells) != len(COLUMNS):
        raise ValueError("a row does not have 16 cells")
    if not all(_WHOLE.fullmatch(cells[i]) for i in (1, 2, 3, 5, 6)):
        raise ValueError("a number is not a whole number")
    if not _START.fullmatch(cells[4]):
        raise ValueError("a start hash is not 16 hex characters")
    m = {"fall_step": int(cells[5]), "breakdown_step": int(cells[6])}
    for name, cell in zip(_DECIMALS, cells[7:12]):
        if cell and not _SIX.fullmatch(cell) or cell == "-0.000000":
            raise ValueError("a measurement is not written with six decimals")
        m[name] = float(cell) if cell else None
    for name, cell in zip(_COUNTS, cells[12:]):
        if cell and not _WHOLE.fullmatch(cell):
            raise ValueError("a count of landings is not a whole number")
        m[name] = int(cell) if cell else None
    return Rollout(cells[0], int(cells[1]), int(cells[2]), int(cells[3]), cells[4], m)


def _possible(m: dict, turning: bool) -> str | None:
    """What cannot be in a rollout's measurements, or None."""
    steps = settled.RULE["steps"]
    fall, broke = m["fall_step"], m["breakdown_step"]
    if fall > steps or broke > steps:
        return "a step is after the last one"
    if broke and fall >= broke:
        return "a fall is not before its breakdown"
    low, tilt = m["lowest_body_m"], m["largest_tilt_deg"]
    if (low is None) != (broke == 1) or (tilt is None) != (broke == 1):
        return "the lowest body and the largest tilt are not both there"
    if low is not None and (fall > 0) != (low < settled.RULE["lowest_body_m"] or tilt > settled.RULE["most_tilt_deg"]):
        return "a fall does not agree with the lowest body and the largest tilt"
    rest = [m[k] for k in ("turn_rad", "drift_m", *_COUNTS)]
    if broke:
        if any(v is not None for v in rest) or m["distance_m"] is not None:
            return "a rollout that broke down has measurements of its last second"
    elif any(v is None for v in rest) or (m["distance_m"] is None) != turning:
        return "a rollout has no measurement where it must have one"
    return None


def read_rollouts(text_: str) -> list[Rollout]:
    """Every line of a rollout file's text, in order. The header and the last newline must be right."""
    if not text_.endswith("\n"):
        raise ValueError("the rollout file does not end with a newline")
    lines = text_[:-1].split("\n")
    if lines[0] != HEADER:
        raise ValueError("the rollout file's header is not the expected one")
    out = []
    for line in lines[1:]:
        cells = line.split(",")
        try:
            out.append(_row(cells))
        except ValueError as e:
            where = f", at run {cells[0]}, condition {cells[1]}, repeat {cells[2]}" if len(cells) > 2 else ""
            raise ValueError(f"{e}{where}") from None
    return out


def check_rollouts(text_: str, *, start: int, attempt: str = "first", sha256: str | None = None) -> list[Rollout]:
    """The one check of a rollout file, for the launcher before it keeps a result and for the reader before it reads.

    Its hash is the recorded one; every run, condition and repeat is there once, in order; every seed is the one its
    place gives; every twin starts the same in both runs; and no row holds values that cannot be. Raises ValueError
    with what is wrong, ending `, at run <r>, condition <c>, repeat <j>` where one row is at fault."""
    from . import conditions

    if sha256 is not None and globals()["sha256"](text_) != sha256:
        raise ValueError("the rollout file is not the one that was recorded")
    rows = read_rollouts(text_)
    want = conditions.expected_rollouts(start, attempt)
    starts: dict[tuple, str] = {}
    count = 0
    for i, (run, condition, repeat, seed, twin, turning) in enumerate(want):
        count += 1
        if i >= len(rows):
            raise ValueError(f"a row is missing, at run {run}, condition {condition}, repeat {repeat}")
        r = rows[i]
        where = f", at run {run}, condition {condition}, repeat {repeat}"
        if (r.run, r.condition, r.repeat) != (run, condition, repeat):
            raise ValueError(f"a row is not in its place{where}")
        if r.seed != seed:
            raise ValueError(f"a seed is not the one its place gives{where}")
        wrong = _possible(r.m, turning)
        if wrong:
            raise ValueError(f"{wrong}{where}")
        if starts.setdefault((twin, condition, repeat), r.start_hash) != r.start_hash:
            raise ValueError(f"a twin does not start as its twin does{where}")
    if len(rows) > count:
        r = rows[count]
        raise ValueError(f"a row is there that belongs to no place, at run {r.run}, condition {r.condition}, repeat {r.repeat}")
    return rows
