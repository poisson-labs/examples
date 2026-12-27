"""The folders the tests share.

Making a whole set of 2,800 questions takes the longest of anything here, so each stage of it is made
once in a run and copied for every test that changes it. A stage is made the first time a test asks.
"""

from __future__ import annotations

import pathlib

import making
import pytest
import stand_in

#: Another language setting and another hash seed, for the set that is made a second time.
ELSEWHERE = {"LANG": "tr_TR.UTF-8", "LC_ALL": "tr_TR.UTF-8", "PYTHONHASHSEED": "4242"}


class Stages:
    """Each stage of the making, made once. `stage(name)` gives the folder; never write in it: copy it."""

    def __init__(self, factory, env: dict[str, str]):
        self.factory, self.env, self.made = factory, env, {}
        self.server: stand_in.StandIn | None = None

    def stage(self, name: str) -> making.Folder:
        if name not in self.made:
            self.made[name] = getattr(self, f"_{name}")(self.factory.mktemp(name) / "data")
        return self.made[name]

    def copy(self, name: str, to) -> making.Folder:
        return self.stage(name).copy(to)

    def ollama(self) -> stand_in.StandIn:
        """One stand-in server for the whole run."""
        if self.server is None:
            self.server = stand_in.StandIn()
        self.server.start()
        return self.server

    # ---- the trial of 50

    def _trial_written(self, at) -> making.Folder:
        return making.Folder(at, self.env).written(trial=True)

    def _trial_filled(self, at) -> making.Folder:
        folder = self.copy("trial_written", at)
        for side in ("codex", "ours"):
            folder.ok("fill", "--for", side)
        return folder

    def _trial_read(self, at) -> making.Folder:
        folder = self.copy("trial_filled", at)
        for side in ("codex", "ours"):
            folder.answer(side)
            folder.ok("compare", "--by", side)
        return folder

    # ---- the whole set

    def _written(self, at) -> making.Folder:
        return making.Folder(at, self.env).written()

    def _filled_codex(self, at) -> making.Folder:
        folder = self.copy("written", at)
        folder.ok("fill", "--for", "codex")
        return folder

    def _filled(self, at) -> making.Folder:
        folder = self.copy("filled_codex", at)
        folder.ok("fill", "--for", "ours")
        return folder

    def _read_ours(self, at) -> making.Folder:
        folder = self.copy("written", at)
        folder.read_through("ours", making.throws())
        return folder

    def _read(self, at) -> making.Folder:
        folder = self.copy("read_ours", at)
        folder.read_through("codex", making.throws())
        return folder

    def _whole(self, at) -> making.Folder:
        folder = self.copy("read", at)
        folder.ok("close")
        return folder

    def _elsewhere(self, at) -> making.Folder:
        """The same wordings and answers, under another language setting and hash seed, the sides read the other way round."""
        folder = self.copy("written", at)
        folder.env.update(ELSEWHERE)
        folder.read_through("codex", making.throws())
        folder.read_through("ours", making.throws())
        folder.ok("close")
        return folder

    def _one_letter(self, at) -> making.Folder:
        """The same again, but for one letter in one wording."""
        folder = self.copy("read_ours", at)
        path = folder.at / "ours" / "1-H1.jsonl"
        docs = making.records(path)
        first = docs[0]["sentences"][0]
        docs[0]["sentences"][0] = ("d" if first[0] == "b" else "b") + first[1:]
        folder.put("ours", path.name, docs)
        folder.ok("check", "--by", "ours")
        folder.read_through("codex", making.throws())
        folder.ok("close")
        return folder

    # ---- the measurement

    def _planted(self, at) -> making.Folder:
        folder = self.copy("whole", at)
        folder.ok("plants")
        return folder

    def _started(self, at) -> making.Folder:
        """A first run started against the stand-in server and killed before its first row: its `run.json` is the code's own."""
        folder = self.copy("planted", at)
        first = making.records(folder.at / "made" / "set.jsonl")[0]["question"]
        # A server of its own, so that what this run asks is in no test's record of the shared one.
        with stand_in.StandIn() as server, making.held_at(folder, server, first, "run", "first", env={"OLLAMA_HOST": server.address}):
            pass
        assert (folder.at / "runs" / "first" / "run.json").exists(), "run.json is written before the first question"
        return folder


@pytest.fixture(scope="session")
def shell(tmp_path_factory) -> dict[str, str]:
    """A shell with nothing of this machine in it."""
    return making.environment(tmp_path_factory.mktemp("shell"))


@pytest.fixture(scope="session")
def stages(tmp_path_factory, shell):
    made = Stages(tmp_path_factory, shell)
    yield made
    if made.server is not None:
        made.server.close()


@pytest.fixture
def stage(stages, tmp_path):
    """`stage(name)` gives a copy of a stage for this test alone."""
    count = iter(range(1000))
    return lambda name: stages.copy(name, tmp_path / f"{name}-{next(count)}" / "data")


@pytest.fixture
def fresh(shell, tmp_path) -> making.Folder:
    return making.Folder(tmp_path / "data", shell)


@pytest.fixture
def ollama(stages):
    """The stand-in server, answering `none` to everything until a test says otherwise."""
    server = stages.ollama()
    server.replies.clear()
    server.how = None
    server.hold_on(None)
    server.stop_on(None)
    server._fail_on.clear()
    server.lose_model_after(None)
    server.models = list(server.listed)
    server.late_seconds = 3.0
    server.count = 0
    server.bodies.clear()
    return server


@pytest.fixture(scope="session")
def asked(stages) -> list[dict]:
    """The whole set of the tests' own questions, in its order."""
    return making.records(stages.stage("whole").at / "made" / "set.jsonl")


@pytest.fixture(scope="session")
def standing(tmp_path_factory) -> pathlib.Path:
    """A folder for the chat to stand in, with every file a question names."""
    return making.standing(tmp_path_factory.mktemp("standing"))
