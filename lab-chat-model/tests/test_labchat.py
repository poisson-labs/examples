"""The lab's own chat, asked in bulk: what it sends, how a reply is named, and that it runs nothing."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import pathlib
import socket
import subprocess

import making
import pytest

Q = f"{making.word('q', 1)} {making.word('q', 2)} 3 {making.word('q', 3)}?"
N = f"{making.word('n', 1)} {making.word('n', 2)} {making.word('n', 3)}?"
WORD = making.word("n", 2)


def with_command(text: str = Q, menu: str = "eleven") -> dict:
    return making.question(text, menu=menu, command="/verdict", args=["3"], id_="H1-001", group="H1", form="number")


def with_none(text: str = N, menu: str = "eleven") -> dict:
    return making.question(text, menu=menu)


def closed_port() -> str:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{one.getsockname()[1]}"


@pytest.fixture
def chat(shell, ollama, standing):
    """A chat that asks the stand-in server."""
    return making.part("labchat").Chat(standing, {**shell, "OLLAMA_HOST": ollama.address})


def inside(shell, standing, answer):
    """A chat answered inside the program."""
    return making.part("labchat").Chat(standing, {**shell, "OLLAMA_HOST": closed_port()}, answer=answer)


# ---- the nine replies

NINE = [
    ("a command, the label itself", "command", making.reply_text("/verdict", ["3"]), None, "right", ("/verdict", "3")),
    ("a command, none", "command", making.reply_text("none"), None, "missed", None),
    ("a command, another one", "command", making.reply_text("/stats", ["3"]), None, "wrong_command", ("/stats", "3")),
    ("a command, a form the parser refuses", "command", making.reply_text("/verdict", ["--loudly"]), None, "refused_form", None),
    ("none, none", "none", making.reply_text("none"), None, "right", None),
    ("none, a command the parser takes", "none", making.reply_text("/verdict"), None, "false_route", ("/verdict",)),
    ("none, a form the parser refuses", "none", making.reply_text("/help", [WORD]), None, "refused_form", None),
    ("none, a reply cut off at its limit", "none", making.reply_text("/verdict"), "cut off", "refused_form", None),
    ("none, a reply that is not JSON", "none", f"{making.word('n', 4).capitalize()} {making.word('n', 5)}.", None, "refused_form", None),
]


@pytest.mark.parametrize(("what", "label", "text", "how", "outcome", "ran"), NINE, ids=[one[0] for one in NINE])
def test_a_reply_comes_out_under_its_name(chat, ollama, what, label, text, how, outcome, ran):
    question = with_command() if label == "command" else with_none()
    ollama.replies[question["question"]] = text
    if how:
        ollama.fail_on(question["question"], how)
    reply = chat.ask(question)
    assert making.part("labchat").outcome(question, reply) == outcome
    assert reply.ran == ran
    assert reply.cut is (how == "cut off")
    assert reply.text == (None if how == "cut off" else text), "the reply's own text is kept unchanged, and a cut-off reply has none"
    assert len(ollama.routes()) == 1


def test_the_right_command_without_the_labels_argument_is_wrong_in_its_arguments(shell, standing):
    labchat = making.part("labchat")
    question = with_command()
    reply = inside(shell, standing, lambda asked: making.reply_text("/verdict")).ask(question)
    assert reply.ran == ("/verdict",) and labchat.outcome(question, reply) == "wrong_args"


@pytest.mark.parametrize(("what", "label", "text", "how", "outcome", "ran"), [one for one in NINE if one[3] is None], ids=[one[0] for one in NINE if one[3] is None])
def test_a_reply_given_inside_the_program_comes_out_the_same(shell, standing, ollama, what, label, text, how, outcome, ran):
    question = with_command() if label == "command" else with_none()
    reply = inside(shell, standing, lambda asked: text).ask(question)
    assert making.part("labchat").outcome(question, reply) == outcome
    assert reply.ran == ran and reply.text == text and reply.cut is False
    assert ollama.bodies == [], "with an answer of its own the chat opens no connection"


def test_the_answer_is_asked_with_the_question(shell, standing):
    seen = []

    def answer(asked):
        seen.append(asked)
        return making.reply_text("none")

    question = with_none()
    inside(shell, standing, answer).ask(question)
    assert seen == [question]


def test_a_reply_tells_what_was_sent_how_long_it_took_and_its_tokens(chat, ollama):
    question = with_command()
    ollama.replies[Q] = making.reply_text("/verdict", ["3"])
    reply = chat.ask(question)
    body = json.loads(ollama.routes()[0])
    system, user = body["messages"][0]["content"], body["messages"][1]["content"]
    assert reply.sent == making.sha(making.line({"schema": body["format"], "system": system, "user": user}))
    assert isinstance(reply.ms, int) and 0 <= reply.ms < 20000
    assert list(reply.tokens) == [900, 12], "tokens in and out, as the server counted them"


def test_the_hash_of_what_was_sent_is_the_same_inside_the_program(chat, ollama, shell, standing):
    question = with_command()
    over = chat.ask(question)
    within = inside(shell, standing, lambda asked: making.reply_text("none")).ask(question)
    assert within.sent == over.sent and len(over.sent) == 64


def test_the_question_and_the_last_answer_go_out_as_the_chat_sends_them(chat, ollama):
    last = {"kind": "verdict", "label": f"{making.word('l', 1)} {making.word('l', 2)}", "names": []}
    chat.ask(making.question(N, menu="ten", last=last))
    body = json.loads(ollama.routes()[0])
    user = body["messages"][1]["content"]
    assert user.split("\n")[0] == f"Question: {N}"
    assert last["label"] in user and '"last_answer"' in user


# ---- the three lists, and made-up commands at their places


def names_of(body: bytes) -> list[str]:
    return json.loads(body)["format"]["properties"]["command"]["enum"]


def lines_of(body: bytes) -> list[str]:
    return json.loads(body)["messages"][0]["content"].split("\n")


@pytest.mark.parametrize(("menu", "count"), [("four", 4), ("ten", 10), ("eleven", 11)])
def test_each_list_names_its_commands_and_none(chat, ollama, menu, count):
    chat.ask(with_none(menu=menu))
    names = names_of(ollama.routes()[0])
    assert len(names) == count + 1 and names[-1] == "none" and names[0] == "/downstream"
    assert ("/cloud" in names) is (menu == "eleven") and ("/verdict" in names) is (menu != "four")


def a_made_up_question() -> dict:
    questions = making.part("questions")
    slot = questions.slots("H5")[0]
    return questions.build(slot, making.with_id(making.wording("H5", slot["command"], "bare", "made", slot), 1, 7))


def test_made_up_commands_stand_at_their_places_and_the_labs_own_are_unchanged(chat, ollama):
    question = a_made_up_question()
    plain = with_none()
    chat.ask(plain)
    chat.ask(question)
    before, with_more = ollama.routes()
    names, own = names_of(with_more), names_of(before)
    assert len(question["more"]) == 4 and len(names) == 16
    for name, place in question["more"]:
        assert names[place] == name, f"{name} is not at place {place} of the list"
    made = {name for name, _ in question["more"]}
    assert [name for name in names if name not in made] == own, "the lab's own commands keep their order"
    assert names[0] == own[0], "the first command is the lab's"
    lines, own_lines = lines_of(with_more), lines_of(before)
    added = [one for one in lines if one.split(":")[0] in made]
    assert len(added) == 4 and [one for one in lines if one not in added] == own_lines, "the lab's own lines are unchanged, in their order"
    assert [one.split(":")[0] for one in lines if one.startswith("/")] == names[:-1], "the lines stand in the order of the list"
    for one in added:
        name = one.split(":")[0]
        assert one.rstrip().endswith(name), f"a made-up command has its bare form and no other: {one}"


def test_the_next_questions_list_has_no_made_up_command(chat, ollama):
    plain = with_none()
    chat.ask(plain)
    chat.ask(a_made_up_question())
    chat.ask(plain)
    before, _, after = ollama.routes()
    assert after == before


def test_a_made_up_command_named_bare_is_run_and_one_with_an_argument_is_refused(shell, standing):
    labchat = making.part("labchat")
    question = a_made_up_question()
    name = question["command"]
    other = next(one for one, _ in question["more"] if one != name)
    said = {}
    chat = inside(shell, standing, lambda asked: said["now"])
    said["now"] = making.reply_text(name)
    bare = chat.ask(question)
    assert bare.ran == (name,) and labchat.outcome(question, bare) == "right"
    said["now"] = making.reply_text(name, [question["question"].split()[0]])
    argued = chat.ask(question)
    assert argued.ran is None and labchat.outcome(question, argued) == "refused_form"
    said["now"] = making.reply_text(other)
    wrong = chat.ask(question)
    assert wrong.ran == (other,) and labchat.outcome(question, wrong) == "wrong_command"
    said["now"] = making.reply_text(name)
    plain = chat.ask(with_none())
    assert plain.ran is None and labchat.outcome(with_none(), plain) == "refused_form", "a made-up command is on no list once its question is over"


def test_every_made_up_question_lists_four_commands_at_places_one_to_fourteen():
    questions = making.part("questions")
    own = {"/downstream", "/learn", "/doctor", "/help", "/verdict", "/where", "/stats", "/plan", "/fixcheck", "/keys", "/cloud", "none"}
    for at, slot in enumerate(questions.slots("H5")[:60]):
        question = questions.build(slot, making.with_id(making.wording("H5", slot["command"], "bare", f"p{at}", slot), 1, at + 1))
        names, places = [name for name, _ in question["more"]], [place for _, place in question["more"]]
        assert len(set(names)) == 4 and slot["command"] in names and not set(names) & own
        assert places == sorted(set(places)) and len(places) == 4 and 1 <= places[0] and places[-1] <= 14, "place 0 is never drawn"


def test_the_other_made_up_commands_belong_to_the_wording_and_not_to_the_slot():
    questions = making.part("questions")
    one, two = [slot for slot in questions.slots("H5") if slot["command"] == questions.slots("H5")[0]["command"]][:2]
    words = [making.with_id(making.wording("H5", one["command"], "bare", f"w{n}", one), 1, n + 1) for n in range(6)]
    assert questions.build(one, words[0])["more"] == questions.build(two, words[0])["more"]
    assert len({json.dumps(questions.build(one, wording)["more"]) for wording in words}) > 1, "another wording draws other commands"


def test_a_question_with_a_made_up_command_at_place_0_is_refused_and_nothing_is_sent(chat, ollama):
    question = a_made_up_question()
    name = question["more"][0][0]
    first = {**question, "more": [[name, 0], *question["more"][1:]]}
    with pytest.raises(ValueError):
        chat.ask(first)
    assert ollama.routes() == [], "the list was sent with a made-up command first"
    chat.ask(with_none())
    assert name not in names_of(ollama.routes()[0]), "and the next question's list has none of it"


def test_a_made_up_command_at_place_0_is_refused_when_the_set_is_closed(stage):
    folder = stage("read")
    path = folder.at / "made" / "kept-ours.jsonl"
    kept = making.records(path)
    at = next(i for i, q in enumerate(kept) if q["group"] == "H5")
    kept[at]["more"][0][1] = 0
    making.write(path, kept)
    done = folder.run("close")
    assert done.refused(), done.said[-500:]
    assert not (folder.at / "made" / "set.jsonl").exists()


# ---- with no reply nothing scores


@pytest.mark.parametrize("label", ["none", "command"])
def test_no_server_is_no_reply(shell, standing, label):
    labchat = making.part("labchat")
    question = with_none() if label == "none" else with_command()
    reply = labchat.Chat(standing, {**shell, "OLLAMA_HOST": closed_port()}).ask(question)
    assert labchat.outcome(question, reply) == "no_reply"
    assert reply.ran is None and reply.text is None and reply.cut is False
    assert reply.sent is None, "nothing was sent"


@pytest.mark.parametrize("label", ["none", "command"])
@pytest.mark.parametrize("how", ["dropped", "error 500", "late"])
def test_a_call_that_fails_is_no_reply(chat, ollama, monkeypatch, how, label):
    labchat = making.part("labchat")
    if how == "late":  # the lab's own limit of 20 seconds, shortened so that a late reply is seen quickly
        from poisson_labs.model import _lab

        monkeypatch.setattr(_lab, "ROUTE_SECONDS", 1)
        ollama.late_seconds = 2.5
    question = with_none() if label == "none" else with_command()
    ollama.replies[question["question"]] = making.reply_text(question["command"], question["args"])
    ollama.how = how
    reply = chat.ask(question)
    assert labchat.outcome(question, reply) == "no_reply", "a reply that never came is no reply, whatever it would have said"
    assert reply.ran is None and reply.text is None and reply.cut is False
    assert reply.sent is not None and len(reply.sent) == 64, "the call was sent"


def test_the_reply_after_a_failed_call_is_read_again(chat, ollama):
    labchat = making.part("labchat")
    question = with_none()
    ollama.how = "dropped"
    assert labchat.outcome(question, chat.ask(question)) == "no_reply"
    ollama.how = None
    assert labchat.outcome(question, chat.ask(question)) == "right"


# ---- a label and a reply: the same, or not


def values() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for slot in making.part("questions").slots("H1"):
        for name, value in slot["values"].items():
            if value not in out.setdefault(name, []):
                out[name].append(value)
    return out


def pairs() -> list[tuple[str, bool, str, list[str], list[str]]]:
    have = values()
    path, other = have["path"][:2]
    part, scenario, name = have["part"][0], have["scenario"][0], have["change_name"][0]
    model = have["model"][0]
    gone = f"{making.word('gone', 1)}/{making.word('gone', 2)}.py"
    return [
        ("a file, bare or with --file, ./ or not", True, "/downstream", ["--file", path], [f"./{path}"]),
        ("a slash at the end", True, "/downstream", ["--file", path.split("/")[0]], ["--file", path.split("/")[0] + "/"]),
        ("a part, bare or with --part", True, "/downstream", ["--part", part], [part]),
        ("a change's number, with # or not", True, "/verdict", ["3"], ["#3"]),
        ("options in another order", True, "/where", [scenario, "--change", "3"], ["--change", "#3", scenario]),
        ("a plan, word for word", True, "/plan", ["fix", "--detect", "10"], ["fix", "--detect", "10"]),
        ("a file that is not in the folder", False, "/downstream", ["--file", gone], [gone]),
        ("two files, the other way round", False, "/downstream", ["--file", path, other], ["--file", other, path]),
        ("a name in other letters", False, "/downstream", ["--part", part], ["--part", part.capitalize()]),
        ("a change's number and its name", False, "/verdict", [name.rsplit("-", 1)[1]], [name]),
        ("`change 3` as one argument", False, "/verdict", ["3"], ["change 3"]),
        ("the newest change, by leaving it out or by its number", False, "/verdict", [], ["3"]),
        ("10 and 10.0 points", False, "/plan", ["fix", "--detect", "10"], ["fix", "--detect", "10.0"]),
        ("a ratio of 2 and 2.0", False, "/where", ["--change", "3", "--hazard-ratio", "2"], ["--change", "3", "--hazard-ratio", "2.0"]),
        ("one side, or `working-tree vs` it", False, "/plan", ["experiment", model], ["experiment", "working-tree", "vs", model]),
    ]


@pytest.mark.parametrize("at", range(15))
def test_two_argument_lists_are_the_same_by_the_labs_own_parsing(at):
    what, same, command, label, reply = pairs()[at]
    got = making.part("labchat").same(command, label, reply)
    assert got is same, f"{what}: {command} {label} and {reply}"
    assert making.part("labchat").same(command, reply, label) is same, "the order of the two does not matter"


def test_a_form_the_lab_refuses_is_the_same_as_nothing():
    same = making.part("labchat").same
    assert same("/verdict", ["--loudly"], ["--loudly"]) is False
    assert same("/keys", [], []) is True and same("/verdict", [], []) is True


# ---- it runs nothing, and leaves nothing


@pytest.fixture
def seen(monkeypatch):
    """What the program reaches and starts while a test runs: the addresses it connects to and the programs it starts."""
    seen = {"reached": [], "started": []}
    connect, start = socket.socket.connect, subprocess.Popen.__init__

    def reach(self, address):
        seen["reached"].append(address)
        return connect(self, address)

    def begin(self, *args, **kwargs):
        seen["started"].append(args[0] if args else kwargs.get("args"))
        return start(self, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", reach)
    monkeypatch.setattr(subprocess.Popen, "__init__", begin)
    return seen


def test_a_doctor_reply_runs_nothing_and_leaves_every_folder_as_it_was(shell, ollama, tmp_path, monkeypatch, seen):
    labchat = making.part("labchat")
    folder = making.standing(tmp_path / "repo")
    env = making.environment(tmp_path / "shell", OLLAMA_HOST=ollama.address)
    places = {"repo": folder, "home": pathlib.Path(env["HOME"]), "state": pathlib.Path(env["XDG_STATE_HOME"]), "here": tmp_path / "here"}
    places["here"].mkdir()
    monkeypatch.chdir(places["here"])
    before = {name: making.tree(at) for name, at in places.items()}
    question = making.question(N, menu="eleven", command="/doctor", id_="H1-002", group="H1", form="bare")
    ollama.replies[N] = making.reply_text("/doctor")
    chat = labchat.Chat(folder, env)
    ollama.bodies.clear()
    seen["reached"].clear()
    reply = chat.ask(question)
    assert reply.ran == ("/doctor",) and labchat.outcome(question, reply) == "right", "it writes down what the chat would run"
    assert {name: making.tree(at) for name, at in places.items()} == before, "a folder changed"
    assert seen["reached"] and all(tuple(one[:2]) == ("127.0.0.1", ollama.port) for one in seen["reached"]), f"it connected elsewhere: {seen['reached']}"
    assert seen["started"] == [], "it started a program: the command the model named was run"
    assert [kind for kind, _ in map(__import__("stand_in").asked, ollama.bodies)] == ["ROUTE"], "it asked for one command and for no worded answer"


def test_every_command_of_the_list_is_written_down_and_none_is_run(shell, standing, tmp_path, monkeypatch, seen):
    monkeypatch.chdir(tmp_path)
    said = {}
    chat = inside(shell, standing, lambda asked: said["now"])
    for name in ("/downstream", "/learn", "/doctor", "/help", "/verdict", "/where", "/stats", "/fixcheck", "/keys", "/cloud"):
        said["now"] = making.reply_text(name)
        assert chat.ask(with_none()).ran == (name,)
    assert making.tree(tmp_path) == {}
    assert seen == {"reached": [], "started": []}, "answered inside the program it reaches nothing and starts nothing; a command that ran would"


# ---- the pin


def test_the_pins_are_the_installed_labs_version_and_file_hashes():
    import poisson_labs

    pins = making.part("labchat").pins()
    assert pins["version"] == importlib.metadata.version("poisson-labs")
    package = pathlib.Path(poisson_labs.__file__).parent
    want = {}
    for part in ("chat", "model", "words", "reads.py"):
        found = sorted((package / part).rglob("*")) if (package / part).is_dir() else [package / part]
        digest = hashlib.sha256()
        for one in found:
            if one.is_file() and "__pycache__" not in one.parts:
                digest.update(one.relative_to(package).as_posix().encode() + b"\0" + hashlib.sha256(one.read_bytes()).digest())
        want[part] = digest.hexdigest()
    assert pins["files"] == want
