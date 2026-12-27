"""What the bulk check sends is, byte for byte, what the lab's own chat sends.

The real chat is run as a person runs it, with lines piped in, against a stand-in Ollama that writes
down every request. Then the same questions are asked through the bulk check. The requests that
choose a command are compared; the ones that word an answer are left aside.

The lab's own stand-in server and its made-up result documents come from a checkout of the lab's
public repo at the installed version's tag. The variable LAB_TESTS names that folder. Without it
these tests fail: they are never skipped.
"""

from __future__ import annotations

import functools
import importlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import making
import pytest
import stand_in


def word(n: int) -> str:
    return making.word("same bytes", n)


#: Questions of words that mean nothing, each holding the value its reply names, and the reply the stand-in gives.
PART, CHANGE, SCENARIO = "refunds-compensation", "3", "refund_request"  # names in the lab's own made-up documents
ASKS = {
    "part": (f"{word(1)} {word(2)} {PART}?", "/downstream", ["--part", PART]),
    "change": (f"{word(3)} {CHANGE} {word(4)}?", "/verdict", [CHANGE]),
    "scenario": (f"{word(5)} {word(6)} {SCENARIO}?", "/where", [SCENARIO]),
    "follow": (f"{word(7)} {word(8)}?", "/where", []),
    "stats": (f"{word(9)} {word(10)}?", "/stats", []),
    "cloud": (f"{word(11)} {word(12)}?", "/cloud", []),
    "none": (f"{word(13)} {word(14)}?", "none", []),
    "odd": (f"{word(15)} {word(16)}?", "/verdict", ["--loudly"]),
    "letters": (f'{word(17)}é : {word(18)} /help ? "{word(19)}" \\ {word(20)}', "/help", []),
}
MENUS = {"four": "no lab server", "ten": "a lab server", "eleven": "a lab server that answers for the send setting"}


def lab_tests() -> pathlib.Path:
    given = os.environ.get("LAB_TESTS")
    assert given, "LAB_TESTS is not set: it must name a checkout of the lab's public repo at the installed version's tag"
    at = pathlib.Path(given).resolve()
    assert (at / "tests" / "f6_read").is_dir() and (at / "contract-tests" / "src").is_dir(), f"{at} does not hold the lab's tests"
    return at


class World:
    """The real chat's requests, made once: for no lab server, for one, and for one that lists /cloud."""

    def __init__(self) -> None:
        tests = lab_tests()
        self.labchat = making.part("labchat")
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="same-bytes-"))
        self.env = making.environment(self.root, POISSON_LAB_HOME=str(self.root / "lab"))
        (self.root / "lab").mkdir()
        self.server = stand_in.StandIn()
        self.env["OLLAMA_HOST"] = self.server.address
        for text, command, args in ASKS.values():
            self.server.say(text, command, args)
        added = [str(tests / "contract-tests" / "src"), str(tests / "tests" / "f6_read"), str(tests / "tests" / "f5_words")]
        sys.path[:0] = added
        keep = dict(os.environ)
        try:
            os.environ.clear()
            os.environ.update(self.env)
            self._make()
        finally:
            os.environ.clear()
            os.environ.update(keep)
            for one in added:
                sys.path.remove(one)

    def _make(self) -> None:
        import poisson_labs_demo
        from poisson_labs import client, reads, words

        docs, backend = importlib.import_module("f5_documents"), importlib.import_module("f6r_backend")
        self.project = self.root / "project"
        shutil.copytree(pathlib.Path(poisson_labs_demo.__file__).parent / "repo", self.project, ignore=shutil.ignore_patterns("ui"))
        setup = self.project / "poisson.toml"
        setup.write_text(setup.read_text().replace("airline-support", docs.SYSTEM))
        self.alone: dict[str, dict[str, tuple[list[bytes], str]]] = {"four": {name: self.real(ASKS[name][0]) for name in ("none", "letters")}}
        self.both = {"four": self.real(ASKS["none"][0], ASKS["letters"][0])}
        self.follow, self.last = {}, {}
        calls = backend.READ_CALLS
        for menu in ("ten", "eleven"):
            backend.READ_CALLS = (*calls, "O16") if menu == "eleven" else calls  # O16 is the send setting, which lists /cloud
            server = backend.Backend(backend.worse_world())
            try:
                (self.root / "lab" / "service.address").write_text(server.address + "\n")
                (self.root / "lab" / "service.token").write_text(server.token + "\n")
                self.alone[menu] = {name: self.real(text) for name, (text, _, _) in ASKS.items() if menu == "eleven" or name != "cloud"}
                self.follow[menu] = self.real(ASKS["change"][0], ASKS["follow"][0])
                verdict = reads.verdict(client.at_home("chat"), docs.SYSTEM, CHANGE)
                answer = words.verdict(verdict.comparison.doc, check=verdict.check.doc, flips={**verdict.pairs.doc, "items": verdict.pair_items})
            finally:
                server.close()
                backend.READ_CALLS = calls
                (self.root / "lab" / "service.address").unlink(missing_ok=True)
            names = [str(value).split(" · ")[0][:80] for row in answer.rows for value in row.values]  # the last answer as the chat keeps it
            self.last[menu] = {"kind": str(answer.kind), "label": (answer.label or "verdict")[:80], "names": names[:40]}

    def real(self, *lines: str) -> tuple[list[bytes], str]:
        """The real program with these lines piped in: the requests that chose a command, and what it printed."""
        self.server.bodies.clear()
        done = subprocess.run([sys.executable, "-m", "poisson_labs"], input="\n".join(lines) + "\n", cwd=self.project, env=self.env,
                              capture_output=True, text=True, timeout=180, check=False)
        assert done.returncode == 0, done.stderr[-2000:]
        return self.server.routes(), done.stdout

    def ours(self, name: str, menu: str, last=None):
        """The same question through the bulk check: the requests it sent, and its reply."""
        text, command, args = ASKS[name]
        self.server.bodies.clear()
        chat = self.labchat.Chat(self.project, self.env)
        reply = chat.ask(making.question(text, menu=menu, command=command, args=args, last=last))
        return self.server.routes(), reply


@functools.cache
def world() -> World:
    return World()


@pytest.fixture(scope="module", autouse=True)
def tidy():
    yield
    if world.cache_info().currsize:
        world().server.close()
        shutil.rmtree(world().root, ignore_errors=True)


def names(body: bytes) -> list[str]:
    return json.loads(body)["format"]["properties"]["command"]["enum"]


def test_without_the_labs_tests_it_fails_and_is_not_skipped(monkeypatch):
    making.part("labchat")
    lab_tests()
    monkeypatch.delenv("LAB_TESTS")
    with pytest.raises(AssertionError, match="LAB_TESTS is not set"):
        lab_tests()


def test_with_no_lab_server_the_four_commands_go_out_as_the_chat_sends_them():
    w = world()
    real, _ = w.both["four"]
    assert len(real) == 2 and names(real[0]) == ["/downstream", "/learn", "/doctor", "/help", "none"]
    sent = [w.ours(name, "four")[0] for name in ("none", "letters")]
    assert [one for part in sent for one in part] == real


@pytest.mark.parametrize(("menu", "count"), [("ten", 10), ("eleven", 11)])
def test_with_a_lab_server_every_question_goes_out_as_the_chat_sends_it(menu, count):
    w = world()
    for name, (real, _) in w.alone[menu].items():
        assert len(real) == 1 and len(names(real[0])) == count + 1, f"{name}: the real chat sent {len(real)} requests for a command"
        sent, _ = w.ours(name, menu)
        assert sent == real, f"{name} on the list of {menu}: what we send is not what the chat sends"


@pytest.mark.parametrize("menu", ["four", "ten", "eleven"])
def test_the_command_the_chat_prints_is_the_one_we_wrote_down(menu):
    w = world()
    for name, (_, printed) in w.alone[menu].items():
        _, command, args = ASKS[name]
        _, reply = w.ours(name, menu)
        want = None if command == "none" or args == ["--loudly"] else (command, *args)
        assert reply.ran == want, name
        if want:
            assert f"→ {' '.join(want)}" in printed, f"{name}: the chat did not print the command we wrote down"
        else:
            assert "→ " not in printed, f"{name}: the chat ran a command and we wrote none down"


@pytest.mark.parametrize("menu", ["ten", "eleven"])
def test_a_follow_up_goes_out_with_the_last_answer_in_it(menu):
    w = world()
    real, _ = w.follow[menu]
    assert len(real) == 2
    first, _ = w.ours("change", menu)
    second, _ = w.ours("follow", menu, last=w.last[menu])
    assert first + second == real
    assert w.last[menu]["label"] in json.loads(real[1])["messages"][1]["content"], "the follow-up holds the last answer"
    bare, _ = w.ours("follow", menu)
    assert bare != [real[1]], "a follow-up without the last answer is another request"


def test_one_space_added_to_one_menu_line_is_caught():
    from poisson_labs.chat import _text  # the lab's own table of lines: one of them gets a space at its end

    w = world()
    real, _ = w.alone["four"]["none"]
    keep = _text._STAGE_2
    try:
        _text._STAGE_2 = (tuple((name, line + " ") if name == "/help" else (name, line) for name, line in keep[0]), keep[1])
        planted, _ = w.ours("none", "four")
    finally:
        _text._STAGE_2 = keep
    again, _ = w.ours("none", "four")
    assert planted != real, "a request with one more space was taken for the same"
    assert again == real
    assert len(planted[0]) == len(real[0]) + 1
