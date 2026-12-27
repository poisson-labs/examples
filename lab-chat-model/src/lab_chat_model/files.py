"""Lines, hashes and draws that are the same on any machine, and the files made of them."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import unicodedata
from collections.abc import Iterable
from typing import Any

from . import settled


class Refused(ValueError):
    """What was asked for is not done. Its text is what is printed after `refused: `."""


class Stop(Exception):
    """The work stops here. Its text is what is printed after `stop: `; the exit code says whether the same command
    takes it up again (2) or not (1)."""

    def __init__(self, words: str, code: int) -> None:
        super().__init__(words)
        self.code = code


# ---- one form for every line


def _no_float(value: Any) -> None:
    if isinstance(value, float):
        raise ValueError(f"a line holds no float: {value}")
    if isinstance(value, dict):
        for one in value.values():
            _no_float(one)
    elif isinstance(value, (list, tuple)):
        for one in value:
            _no_float(one)


def line(doc: Any) -> str:
    """One record as one line: sorted keys, no spaces, letters as they are, one form of Unicode, no float."""
    _no_float(doc)
    return unicodedata.normalize("NFC", json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))) + "\n"


def _float_read(text: str) -> None:
    raise ValueError(f"a line holds no float: {text}")


def parsed(text: str, where: str) -> Any:
    """A line the code wrote, read back. One that is not exactly as `line` writes it is refused."""
    try:
        doc = json.loads(text, parse_float=_float_read)
        if line(doc) == text:
            return doc
    except (ValueError, RecursionError):
        pass
    raise Refused(f"{where} is not as the code wrote it")


# ---- hashes and draws


def digest_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(path: str | os.PathLike[str]) -> str:
    return digest_of(pathlib.Path(path).read_bytes())


def digest_tree(files: Iterable[tuple[str, bytes]]) -> str:
    """One hash over files: for each, in the order of their paths, the path, a zero byte and the file's own hash."""
    whole = hashlib.sha256()
    for name, data in sorted(files, key=lambda one: pathlib.PurePosixPath(one[0])):
        whole.update(name.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    return whole.hexdigest()


def under(top: pathlib.Path, part: str = "") -> list[tuple[str, bytes]]:
    """Every file at or below `top/part`, named from `top`. Compiled files are left out."""
    at = top / part
    found = at.rglob("*") if at.is_dir() else [at]
    return [(one.relative_to(top).as_posix(), one.read_bytes()) for one in found if one.is_file() and "__pycache__" not in one.parts]


def number(*key: Any) -> int:
    """The draw for a key: the first 8 bytes of a hash of the seed and the key."""
    return int.from_bytes(hashlib.sha256("|".join([settled.SEED, *map(str, key)]).encode("utf-8")).digest()[:8], "big")


def dealt(things: Iterable[Any], *key: Any) -> list[Any]:
    """The things in a drawn order: each place gets a number, and a tie goes to the lower place."""
    things = list(things)
    return [things[at] for at in sorted(range(len(things)), key=lambda at: (number(*key, at), at))]


# ---- files


def write(path: pathlib.Path, text: str) -> None:
    """A whole file in one step: a reader, or a machine that stops half way, never sees a part of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with open(part, "wb") as handle:
        handle.write(text.encode("utf-8"))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(part, path)


def write_lines(path: pathlib.Path, docs: Iterable[Any]) -> None:
    write(path, "".join(map(line, docs)))


def read_lines(path: pathlib.Path) -> list[Any]:
    """Every record of a file the code wrote; none when the file is not there."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return []
    try:
        lines = data.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        raise Refused(f"{path.name} is not as the code wrote it") from None
    if lines.pop():
        raise Refused(f"{path.name} is not as the code wrote it: its last line has no end")
    return [parsed(text + "\n", f"line {at} of {path.name}") for at, text in enumerate(lines, 1)]


def read_one(path: pathlib.Path) -> Any:
    """The one record of a file the code wrote; None when the file is not there."""
    docs = read_lines(path)
    if len(docs) > 1:
        raise Refused(f"{path.name} is not as the code wrote it: it holds one record")
    return docs[0] if docs else None


def handed(path: pathlib.Path) -> list[tuple[int, Any]]:
    """The lines of a file a person or a model wrote, by their number from 1, blank ones left out. Keys may be in any
    order; a line that is no JSON comes as None. The file itself is never written to."""
    out: list[tuple[int, Any]] = []
    for at, raw in enumerate(path.read_bytes().split(b"\n"), 1):
        if raw.strip():
            try:
                out.append((at, json.loads(raw.decode("utf-8"))))
            except (ValueError, RecursionError):
                out.append((at, None))
    return out
