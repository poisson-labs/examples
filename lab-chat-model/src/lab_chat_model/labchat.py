"""The lab's own chat, asked in bulk. The only file here that touches the lab's private names.

`Chat` is the lab's chat session with a screen that prints nothing and two methods changed: the command the model
chose is written down and not run, and the model's one call is wrapped, so that the reply's own text and a hash of what
was sent are kept. Which commands are listed, the request, the reading of a reply, the refusal of a form and the taking
out of numbers a question does not hold are the installed lab's own code.

The names used here are not promised by the lab, so the code is held to one version by the hashes in `lab.json`.
"""

from __future__ import annotations

import contextlib
import dataclasses
import functools
import importlib.metadata
import json
import os
import pathlib
import re
import shutil
import tempfile
import threading
import time
import weakref
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any

import poisson_labs
from poisson_labs import model, reads
from poisson_labs.chat import _files, _results, _screen, _text
from poisson_labs.chat._session import Refused as FormRefused
from poisson_labs.chat._session import Session, parse_downstream
from poisson_labs.model import _lab, _ollama
from poisson_labs.model import _text as _model_text

from . import files, settled

TAG, DIGEST = model.DEFAULT_TAG, model.DEFAULT_MANIFEST
#: Whether the lab's result commands and its send setting are listed, for each of the three lists.
_LISTS = {"four": (False, False), "ten": (True, False), "eleven": (True, True)}

# ---- the lists of commands


@contextlib.contextmanager
def _listed(menu: str, more: Sequence[Sequence[Any]] = ()) -> Iterator[None]:
    """The lab's lists as the chat has them for one menu, with made-up commands at their places. On the way out they
    are what they were."""
    if any(place not in settled.PLACES for _, place in more):
        raise files.Refused("a made-up command stands at a place that is never drawn")
    was = dict(_text._LISTED_NOW)
    results, cloud = _LISTS[menu]
    try:
        _text.list_results(results)
        _text.list_cloud(cloud)
        names, forms = list(_text.MAY_NAME), dict(_text.MAY_NAME)
        everything = list(_text.NAMES)
        for name, place in sorted(more, key=lambda one: one[1]):
            names.insert(place, name)
            everything.insert(place, name)
            forms[name] = (name,)
        if more:
            _text.MAY_NAME = {name: forms[name] for name in names}
            _text.ONE_LINE = {**_text.ONE_LINE, **{name: settled.MADE_UP[name] for name, _ in more}}
            _text.NAMES = tuple(everything)
        yield
    finally:
        _text.list_results(was["results"])
        _text.list_cloud(was["cloud"])


@functools.cache
def names(menu: str) -> tuple[str, ...]:
    """The commands of one of the lab's lists, in its order."""
    with _listed(menu):
        return tuple(_text.MAY_NAME)


@functools.cache
def options() -> frozenset[str]:
    """Every option in the lab's forms: `--file`, `--detect` and so on."""
    with _listed("eleven"):
        return frozenset(re.findall(r"--[a-z-]+", " ".join(form for forms in _text.MAY_NAME.values() for form in forms)))


def lines() -> list[str]:
    """What the lab says of each command on its longest list, with its forms."""
    with _listed("eleven"):
        return [f"{name}: {_text.ONE_LINE[name]}. Forms: {' | '.join(forms)}" for name, forms in _text.MAY_NAME.items()]


def glossary() -> list[str]:
    return _model_text._glossary_lines(_model_text.glossary()).split("\n")


def floor(question: Mapping[str, Any]) -> str:
    """The command the lab's own keyword table gives a question, with the question's list shown."""
    with _listed(question["menu"]):
        return _text.closest(question["question"])


# ---- the folders the chat stands in and keeps its state in


def _temporary(owner: Any) -> str:
    """A folder of its own for `owner`, removed with it, or when the program ends."""
    folder = os.path.realpath(tempfile.mkdtemp(prefix="lab-chat-model-"))
    weakref.finalize(owner, shutil.rmtree, folder, ignore_errors=True)
    return folder


@functools.cache
def standing() -> str:
    """A temporary folder with an empty file at every path a question can name."""
    folder = _temporary(standing)
    for path in settled.VALUES["path"]:
        at = pathlib.Path(folder, path)
        at.parent.mkdir(parents=True, exist_ok=True)
        at.touch()
    return folder


# ---- one question


@dataclasses.dataclass(frozen=True)
class Reply:
    ran: tuple[str, ...] | None  # the command the chat would run, with its arguments
    text: str | None             # the reply's own text
    cut: bool                    # something came, and the lab dropped it as cut off
    sent: str | None             # the hash of what was sent; None when nothing was
    ms: int
    tokens: list[int] | None     # in and out


class _Quiet:
    """The chat's plain screen, printing nothing."""

    drawn, script = False, True

    def emit(self, items: Any) -> list[str]:
        return []

    def echo(self, mark: str, text: str) -> Any:
        return _screen.Item(text=f"{mark} {text}")

    def wait(self, worker: threading.Thread, cancel: threading.Event, limit: float) -> bool:
        worker.join(limit)
        if worker.is_alive():
            cancel.set()
        return False


class _Call:
    """What one question's call sent and got. Each question has its own, so that a reply that comes too late, in a
    thread nobody waits for any more, is written into no other question's."""

    def __init__(self) -> None:
        self.line: Any = None
        self.system: str | None = None
        self.sent: str | None = None
        self.got: tuple[str | None, Any] = (None, None)

    def reply(self) -> tuple[str | None, Any]:
        """The text and the usage that came, or neither: the lab has given a call up once its line is stopped."""
        return (None, None) if self.line is None or self.line.stopped else self.got


class Chat(Session):
    """The lab's chat, asked one question at a time. With `answer`, a function from a question to a reply's text, no
    connection is opened. `change` puts one line of the lab's text in place of another."""

    def __init__(self, folder: str | os.PathLike[str], environ: Mapping[str, str], answer: Callable[[Any], str] | None = None,
                 *, change: tuple[str, str] | None = None) -> None:
        super().__init__(str(folder), _Quiet(), {**environ, "XDG_STATE_HOME": _temporary(self)})
        self._answer, self._change = answer, change
        self._asked: Any = None
        self._ran: tuple[str, ...] | None = None
        self._now = _Call()

    def _command(self, name: str, args: list[str], question: str | None) -> None:
        """The first of the two changes: the command is written down, and nothing is run."""
        self._ran = (name, *args)

    def _choose(self) -> Any:
        if self._answer is None:
            super()._choose()
        else:
            self.model = _lab._OllamaModel(TAG, self.environ)
        if self.model is not None:
            self.model._ask = functools.partial(self._wrapped, self._now, self.model._ask)
        return self.model

    def _wrapped(self, call: _Call, ask: Callable[..., Any], line: Any, *, kind: str, system: str, user: str, schema: Any) -> Any:
        """The second: the model's one call, with what it sent and what it got written down. A reply counts as come
        only once the lab's own call has given back a text or a usage."""
        if self._change is not None:
            old, new = self._change
            system = "\n".join(new if one == old else one for one in system.split("\n"))
        call.line, call.system = line, system
        call.sent = files.digest_of(files.line({"schema": schema, "system": system, "user": user}).encode("utf-8"))
        if self._answer is None:
            call.got = ask(line, kind=kind, system=system, user=user, schema=schema)
        else:
            call.got = (self._answer(self._asked), None)
        return call.got

    def ask(self, question: Mapping[str, Any]) -> Reply:
        last = question["last"]
        with _listed(question["menu"], question["more"]):
            self._asked, self._ran, self._now = question, None, _Call()
            self._printed.clear()
            self.last = None if last is None else model.LastAnswer(kind=last["kind"], label=last["label"], names=tuple(last["names"]))
            began = time.monotonic()
            self._free(question["question"])
            took = time.monotonic() - began
        text, usage = self._now.reply()
        tokens = None if usage is None else [usage.input_tokens, usage.output_tokens]
        return Reply(ran=self._ran, text=text, cut=text is None and usage is not None, sent=self._now.sent, ms=round(1000 * took), tokens=tokens)


def system(menu: str) -> str:
    """The text the lab's chat sends a model with one of its lists, whole, as its own code makes it."""
    chat = Chat(standing(), {}, answer=lambda question: reply_text("none"))
    chat.ask({"last": None, "menu": menu, "more": [], "question": "?"})
    assert chat._now.system is not None
    return chat._now.system


# ---- what a reply comes to


def reply_text(command: str, args: Sequence[str] = ()) -> str:
    return json.dumps({"command": command, "args": list(args)})


def named(text: str | None) -> Any:
    """The command a reply's text names, whatever its arguments; None when it names none that can be read."""
    try:
        return json.loads(text or "")["command"]
    except (TypeError, ValueError, KeyError, RecursionError):
        return None


def outcome(question: Mapping[str, Any], reply: Reply) -> str:
    if reply.text is None and not reply.cut:
        return "no_reply"
    none = question["command"] == "none"
    if reply.ran is None:
        if named(reply.text) != "none":
            return "refused_form"
        return "right" if none else "missed"
    if none:
        return "false_route"
    if reply.ran[0] != question["command"]:
        return "wrong_command"
    return "right" if same(question["command"], question["args"], reply.ran[1:]) else "wrong_args"


def _change(name: str | None) -> Any:
    """A change by its number, `3` or `#3`, or by its name."""
    held = None if name is None else reads.is_number(name)
    return name if held is None else held


def _meant(command: str, args: Sequence[str]) -> Any:
    """What the lab's own parser makes of a command's arguments. A form it does not take is an error."""
    args = list(args)
    if command == "/downstream":
        return parse_downstream(args, standing())[0]
    if command in ("/verdict", "/stats"):
        return _change(_results.parse_change(args))
    if command == "/where":
        asked = _results.parse_where(args)
        return dataclasses.replace(asked, change=_change(asked.change))
    if command == "/fixcheck":
        return _results.parse_fixcheck(args)
    if command == "/plan" and args[:1] == ["fix"]:
        return _results.parse_fix(args[1:])
    if command == "/plan" and args[:1] == ["experiment"]:
        return _results.parse_experiment(args[1:])
    if command == "/plan" or args:
        raise _results.Wrong
    return None


def takes(command: str, args: Sequence[str]) -> bool:
    """Whether the lab takes a command in this form."""
    try:
        _meant(command, args)
    except (FormRefused, _results.Wrong):
        return False
    return True


def same(command: str, a: Sequence[str], b: Sequence[str]) -> bool:
    """Whether two argument lists mean the same to the lab. A form it refuses means nothing, not even the same as itself."""
    return takes(command, a) and takes(command, b) and _meant(command, a) == _meant(command, b)


# ---- which lab, and which model

PARTS = ("chat", "model", "words", "reads.py")


def pins() -> dict[str, Any]:
    """The installed lab's version, and a hash of each part of it the chat's request is made from."""
    package = pathlib.Path(poisson_labs.__file__).parent
    return {"files": {part: files.digest_tree(files.under(package, part)) for part in PARTS}, "version": importlib.metadata.version("poisson-labs")}


def server(environ: Mapping[str, str]) -> tuple[str, str | None, str | None]:
    """Ollama's address, its version, and the digest it has the chat's model under. The version is None when nothing
    answers, the digest when the model is not there."""
    seen = _ollama.status(environ)
    at = environ.get("OLLAMA_HOST", "") if seen.address is None else seen.address.shown
    return at, seen.version, seen.digest(TAG)


def chosen(environ: Mapping[str, str]) -> str:
    """The model the lab's chat would use for the person who runs this, by the choice they have made in it."""
    choice = model.choice(environ=environ, state_dir=_files.state_dir(environ))
    return choice.model or "no model"
