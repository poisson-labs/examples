"""The commands: `python -m lab_chat_model --data FOLDER <command>`.

Exit 0: done. Exit 1: refused, or a check did not pass; the last line starts `refused:` or `stop:`. Exit 2: cut off, and
the same command takes it up again.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import shlex
import sys
from typing import NoReturn

from . import measure, questions, settled
from .files import Refused, Stop


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        """A command that was typed wrong is a refusal like any other, and not a run that was cut off."""
        raise Refused(f"{message}; {self.prog} --help says what there is")


def _run_name(text: str) -> str:
    if text not in ("first", "second") and not re.fullmatch(r"line-[1-9][0-9]*", text):
        raise argparse.ArgumentTypeError("a run is first, second, or line-<n>")
    return text


def _batch(text: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", text):
        raise argparse.ArgumentTypeError("a batch is a whole number from 1")
    return int(text)


def _parser() -> argparse.ArgumentParser:
    path = pathlib.Path
    top = _Parser(prog="python -m lab_chat_model", description="How often the lab's chat picks the right command.")
    top.add_argument("--data", type=path, required=True, metavar="FOLDER", help="where the questions, the runs and the result are kept")
    commands = top.add_subparsers(dest="command", required=True, metavar="COMMAND", parser_class=_Parser)

    def command(name: str, text: str, *, side: str | None = None, other: bool = False) -> argparse.ArgumentParser:
        made = commands.add_parser(name, help=text, description=text)
        if side:
            made.add_argument(side, dest="side", choices=sorted(settled.SIDES, reverse=True), required=True, help="which side")
        if other:
            made.add_argument("--other", type=path, action="append", default=[], metavar="USED", help="another set's used.json, held against these wordings")
        return made

    command("pin", "hold the code to the installed lab").add_argument("--wheel", type=path, required=True, metavar="FILE", help="the lab's wheel, as downloaded from PyPI")
    give = command("give", "write the brief and the list of what a side writes", side="--to", other=True)
    give.add_argument("--batch", type=_batch, required=True, metavar="N", help="the batch, from 1")
    give.add_argument("--trial", action="store_true", help="the trial: 50 questions")
    command("check", "check every wording a side wrote", side="--by", other=True)
    command("fill", "put wordings in the slots a side reads, and write its next files to read", side="--for", other=True)
    command("compare", "hold a side's answers against the labels", side="--by")
    command("close", "write the finished set")
    split = command("split", "check that two sets share nothing")
    split.add_argument("one", type=path, metavar="ONE", help="a set's used.json")
    split.add_argument("two", type=path, metavar="TWO", help="the other's")
    command("plants", "run the tests and four scripted routers on the finished set")
    run = command("run", "ask the model")
    run.add_argument("name", type=_run_name, metavar="NAME", help="first, second, or line-<n>")
    run.add_argument("--line", type=path, metavar="FILE", help="a changed line of the lab's text, for line-<n>")
    command("decide", "count the first run and decide")
    return top


def _do(given: argparse.Namespace) -> None:
    data = given.data.resolve()
    if given.command == "pin":
        measure.pin(given.wheel)
    elif given.command == "give":
        words = [sys.executable, "-m", "lab_chat_model", "--data", str(data), "check", "--by", given.side, *(part for one in given.other for part in ("--other", str(one)))]
        questions.give(data, given.side, given.batch, trial=given.trial, check=shlex.join(words), others=given.other)
    elif given.command == "check":
        questions.check(data, given.side, given.other)
    elif given.command == "fill":
        questions.fill(data, given.side, given.other)
    elif given.command == "compare":
        questions.compare(data, given.side)
    elif given.command == "close":
        questions.close(data)
    elif given.command == "split":
        questions.split(given.one, given.two)
    elif given.command == "plants":
        measure.plants(data)
    elif given.command == "run":
        measure.run(data, given.name, given.line)
    else:
        measure.decide_run(data)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    try:
        _do(_parser().parse_args())
        return 0
    except Stop as stop:
        words, code = f"stop: {stop}", stop.code
    except Refused as refused:
        words, code = f"refused: {refused}", 1
    except OSError as failed:
        words, code = f"refused: {failed.filename or 'a file'}: {failed.strerror or failed}", 1
    except KeyboardInterrupt:
        words, code = "stop: cut off. Give the same command again.", 2
    sys.stdout.flush()
    print(words, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
