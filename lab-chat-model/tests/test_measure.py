"""A run: what it refuses at its start, that no row is lost or written twice, and the four scripted routers."""

from __future__ import annotations

import collections
import json
import os
import pathlib
import shutil
import socket

import making
import pytest
import stand_in

FIELDS = {"args", "command", "cut", "id", "ms", "outcome", "reply", "sent", "tokens", "trial"}


def at(server) -> dict[str, str]:
    return {"OLLAMA_HOST": server.address}


def rows_of(folder: making.Folder, name: str = "first", file: str = "rows.jsonl") -> list[dict]:
    path = folder.at / "runs" / name / file
    return making.records(path) if path.exists() else []


def closed_port() -> str:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{one.getsockname()[1]}"


def model():
    from poisson_labs import model  # the lab's public names for the model it asks for

    return model


def refused_before_a_question(folder, server, words: str, *command: str, env=None) -> making.Done:
    server.bodies.clear()  # what the making of the folder asked is not this command's
    done = folder.run(*(command or ("run", "first")), env={**at(server), **(env or {})})
    assert done.code == 1 and done.last == f"refused: {words}", f"exit {done.code}: {done.said[-600:]}"
    assert server.routes() == [], "a question was sent before the refusal"
    return done


# ---- what a run refuses at its start


def test_a_run_starts_when_nothing_is_wrong(stage, ollama, asked):
    folder = stage("planted")
    with making.held_at(folder, ollama, asked[2]["question"], "run", "first", env=at(ollama)):
        assert [row["id"] for row in rows_of(folder)] == [asked[0]["id"], asked[1]["id"]]


@pytest.mark.parametrize("part", ["chat", "model", "words", "reads.py"])
def test_a_lab_that_is_not_the_pinned_one_is_refused(stage, ollama, tmp_path, part):
    import poisson_labs

    copy = tmp_path / "lab" / "poisson_labs"
    shutil.copytree(pathlib.Path(poisson_labs.__file__).parent, copy, ignore=shutil.ignore_patterns("__pycache__"))
    one = copy / part if part.endswith(".py") else sorted((copy / part).rglob("*.py"))[0]
    one.write_bytes(one.read_bytes() + b"\n")  # one byte more in one file of the lab
    path = os.pathsep.join([str(copy.parent), *filter(None, [os.environ.get("PYTHONPATH")])])
    refused_before_a_question(stage("planted"), ollama, f"the installed lab is not the pinned one: {part} differs", env={"PYTHONPATH": path})


def test_no_server_is_refused(stage, ollama):
    folder, nowhere = stage("planted"), closed_port()
    done = folder.run("run", "first", env={"OLLAMA_HOST": nowhere})
    assert done.code == 1 and done.last.startswith("refused: no Ollama answers at ") and nowhere in done.last, done.said[-600:]
    assert not (folder.at / "runs" / "first" / "rows.jsonl").exists()


def test_a_missing_model_is_refused(stage):
    with stand_in.StandIn(models=[("other:made-up", "1" * 64)]) as server:
        refused_before_a_question(stage("planted"), server, f"{model().DEFAULT_TAG} is not here, not {model().DEFAULT_MANIFEST}")


def test_a_model_with_another_digest_is_refused(stage):
    with stand_in.StandIn(models=[(model().DEFAULT_TAG, "1" * 64)]) as server:
        refused_before_a_question(stage("planted"), server, f"{model().DEFAULT_TAG} is {'1' * 64}, not {model().DEFAULT_MANIFEST}")


def test_another_model_chosen_for_the_chat_is_refused(stage, tmp_path):
    other = "other:made-up"
    with stand_in.StandIn(models=[(model().DEFAULT_TAG, model().DEFAULT_MANIFEST), (other, "1" * 64)]) as server:
        folder = stage("planted")
        env = making.environment(tmp_path / "shell", **at(server))
        state = pathlib.Path(env["XDG_STATE_HOME"]) / "poisson-labs"
        # A model behind an API, chosen as a person chooses it. Where the lab cannot take that choice with no key and no
        # package for it, another local model is chosen in the same way: either is a model the measurement is not of.
        model().command(["api", f"http://{server.address}/v1", "made-up"], environ=env, state_dir=state)
        if model().choice(environ=env, state_dir=state).kind != "api":
            model().command(["ollama", other], environ=env, state_dir=state)
        chosen = model().choice(environ=env, state_dir=state)
        assert chosen.model in ("made-up", other)
        refused_before_a_question(folder, server, f"the chat would use {chosen.model}", env=env)


def test_a_set_changed_after_closing_is_refused(stage, ollama):
    folder = stage("planted")
    path = folder.at / "made" / "set.jsonl"
    data = path.read_bytes()
    word = making.records(path)[0]["question"].split()[0].encode()
    path.write_bytes(data.replace(word, word[:-1] + (b"a" if word[-1:] != b"a" else b"i"), 1))
    refused_before_a_question(folder, ollama, "the set is not the one that was closed")


def test_a_run_without_the_plants_is_refused(stage, ollama):
    refused_before_a_question(stage("whole"), ollama, "the plants have not passed on this set, code and lab")


def test_plants_that_failed_are_refused(stage, ollama):
    folder = stage("planted")
    path = folder.at / "made" / "plants.json"
    text = path.read_text(encoding="utf-8")
    assert '"passed":true' in text
    path.write_text(text.replace('"passed":true', '"passed":false'), encoding="utf-8")
    refused_before_a_question(folder, ollama, "the plants have not passed on this set, code and lab")


def test_plants_made_for_another_set_are_refused(stage, stages, ollama):
    folder, other = stage("planted"), stages.stage("one_letter")
    path = folder.at / "made" / "plants.json"
    mine, theirs = making.digest(folder.at / "made" / "set.jsonl"), making.digest(other.at / "made" / "set.jsonl")
    text = path.read_text(encoding="utf-8")
    assert mine in text, "plants.json holds the hash of the set it was made for"
    path.write_text(text.replace(mine, theirs), encoding="utf-8")
    refused_before_a_question(folder, ollama, "the plants have not passed on this set, code and lab")


def test_plants_made_for_another_lab_are_refused(stage, ollama):
    folder = stage("planted")
    path = folder.at / "made" / "plants.json"
    text = path.read_text(encoding="utf-8")
    lab = making.part("labchat").pins()["files"]["chat"]
    assert lab in text, "plants.json holds the hashes of the lab it was made with"
    path.write_text(text.replace(lab, "0" * 64), encoding="utf-8")
    refused_before_a_question(folder, ollama, "the plants have not passed on this set, code and lab")


def test_plants_made_for_other_code_are_refused(stage, ollama):
    folder = stage("started")
    code = json.loads((folder.at / "runs" / "first" / "run.json").read_text(encoding="utf-8"))["code"]
    path = folder.at / "made" / "plants.json"
    text = path.read_text(encoding="utf-8")
    assert code in text, "plants.json holds the hash of the code it was made with, the one run.json holds"
    path.write_text(text.replace(code, "".join("1" if one == "0" else "0" for one in code)), encoding="utf-8")
    refused_before_a_question(folder, ollama, "the plants have not passed on this set, code and lab")


def test_a_second_run_before_the_first_is_refused(stage, ollama):
    refused_before_a_question(stage("planted"), ollama, "the first run is not whole", "run", "second")


def test_a_second_run_before_the_first_is_whole_is_refused(stage, ollama, asked):
    folder = stage("started")
    with making.held_at(folder, ollama, asked[3]["question"], "run", "first", env=at(ollama)):
        pass
    assert len(rows_of(folder)) == 3
    ollama.bodies.clear()
    refused_before_a_question(folder, ollama, "the first run is not whole", "run", "second")


# ---- a run goes on only as it was started


CHANGED = {
    "code": "0" * 64,
    "lab": None,
    "line": {"new": "x", "old": "y"},
    "model": None,
    "name": "second",
    "ollama": "0.0.1",
    "schema": "lab-chat-model.run/0",
    "set": "0" * 64,
    "thrown": "0" * 64,
}


def test_run_json_holds_what_the_run_was_started_with(stages):
    folder = stages.stage("started")
    doc = json.loads((folder.at / "runs" / "first" / "run.json").read_text(encoding="utf-8"))
    assert set(doc) == set(CHANGED)
    assert doc["name"] == "first" and doc["line"] is None and doc["schema"] == "lab-chat-model.run/1" and doc["ollama"] == "0.40.26"
    assert doc["model"] == {"digest": model().DEFAULT_MANIFEST, "tag": model().DEFAULT_TAG}
    assert doc["set"] == making.digest(folder.at / "made" / "set.jsonl") and doc["thrown"] == making.digest(folder.at / "made" / "thrown.jsonl")
    pins = making.part("labchat").pins()
    assert doc["lab"]["version"] == pins["version"] and doc["lab"]["files"] == pins["files"] and len(doc["lab"]["wheel"]) == 64
    assert len(doc["code"]) == 64


@pytest.mark.parametrize("field", sorted(CHANGED))
def test_a_run_started_with_another_field_is_refused_naming_it(stage, ollama, field):
    folder = stage("started")
    path = folder.at / "runs" / "first" / "run.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    if field == "lab":
        doc["lab"] = {**doc["lab"], "wheel": "".join("1" if one == "0" else "0" for one in doc["lab"]["wheel"])}
    elif field == "model":
        doc["model"] = {**doc["model"], "digest": "1" * 64}
    else:
        doc[field] = CHANGED[field]
    path.write_text(making.line(doc), encoding="utf-8")
    refused_before_a_question(folder, ollama, f"this run was started with another {field}")
    assert rows_of(folder) == []


def test_a_run_taken_up_on_another_version_of_the_server_is_refused(stage):
    with stand_in.StandIn(version="9.9.9") as server:
        refused_before_a_question(stage("started"), server, "this run was started with another ollama")


# ---- killed and taken up again


def test_each_row_is_on_the_disk_before_the_next_question_is_asked(stage, ollama, asked):
    folder = stage("started")
    for question in asked[:9:2]:
        ollama.replies[question["question"]] = making.label(question)
    with making.held_at(folder, ollama, asked[9]["question"], "run", "first", env=at(ollama)):
        rows = rows_of(folder)
        assert [row["id"] for row in rows] == [q["id"] for q in asked[:9]], "nine questions were answered and the tenth is held: nine rows"
        data = (folder.at / "runs" / "first" / "rows.jsonl").read_bytes()
        assert data.endswith(b"\n") and making.not_canonical(folder.at / "runs" / "first" / "rows.jsonl") == []
    sent = ollama.questions()
    assert sent[0] not in {q["question"] for q in asked}, "a warm-up question that is not in the set comes first"
    assert sent[1:] == [q["question"] for q in asked[:10]], "one question at a time, in the set's order"
    for n, (row, question) in enumerate(zip(rows, asked, strict=False)):
        assert set(row) == FIELDS and row["trial"] is None and row["cut"] is False
        right = n % 2 == 0
        assert row["outcome"] == ("right" if right else "missed")
        assert row["reply"] == (making.label(question) if right else making.reply_text("none"))
        assert (row["command"], row["args"]) == ((question["command"], question["args"]) if right else (None, []))
        assert isinstance(row["ms"], int) and row["tokens"] == [900, 12] and len(row["sent"]) == 64


def unbroken(stage, ollama, asked, upto: int) -> list[dict]:
    folder = stage("started")
    with making.held_at(folder, ollama, asked[upto]["question"], "run", "first", env=at(ollama)):
        pass
    return rows_of(folder)


def without_ms(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in row.items() if k != "ms"} for row in rows]


def test_a_run_killed_and_taken_up_gives_the_rows_of_an_unbroken_one(stage, ollama, asked):
    whole = unbroken(stage, ollama, asked, 14)
    folder = stage("started")
    for stop in (4, 5, 11, 14):
        with making.held_at(folder, ollama, asked[stop]["question"], "run", "first", env=at(ollama)):
            assert len(rows_of(folder)) == stop
    got = rows_of(folder)
    assert [row["id"] for row in got] == [q["id"] for q in asked[:14]], "each id once, in order"
    assert without_ms(got) == without_ms(whole)


def test_a_run_killed_in_the_middle_of_a_line_drops_the_half_line_and_asks_it_again(stage, ollama, asked):
    whole = unbroken(stage, ollama, asked, 8)
    folder = stage("started")
    with making.held_at(folder, ollama, asked[5]["question"], "run", "first", env=at(ollama)):
        pass
    path = folder.at / "runs" / "first" / "rows.jsonl"
    half = making.line({**rows_of(folder)[-1], "id": asked[5]["id"]})
    path.write_bytes(path.read_bytes() + half[: len(half) // 2].encode())
    ollama.bodies.clear()
    with making.held_at(folder, ollama, asked[8]["question"], "run", "first", env=at(ollama)):
        pass
    assert without_ms(rows_of(folder)) == without_ms(whole)
    assert asked[5]["question"] in ollama.questions(), "the question of the half line is asked again"
    assert asked[4]["question"] not in ollama.questions(), "a question that has its row is not asked again"


def a_run_of_six(stage, ollama, asked) -> making.Folder:
    folder = stage("started")
    with making.held_at(folder, ollama, asked[6]["question"], "run", "first", env=at(ollama)):
        pass
    ollama.bodies.clear()
    return folder


def not_this_runs(folder: making.Folder, server, asked, change, *ids: str) -> None:
    """The rows changed by hand, the same command given again: refused, naming the row, and no question of the set is asked."""
    path = folder.at / "runs" / "first" / "rows.jsonl"
    making.write(path, change(making.records(path)))
    before = path.read_bytes()
    done = folder.run("run", "first", env=at(server))
    assert done.code == 1 and done.last in {f"refused: rows.jsonl is not this run's: {one}" for one in ids}, f"exit {done.code}: {done.said[-600:]}"
    assert not set(server.questions()) & {q["question"] for q in asked}, "a question of the set was asked before the refusal"
    assert path.read_bytes() == before, "a refusal changes no row"


def test_a_row_there_twice_is_refused(stage, ollama, asked):
    folder = a_run_of_six(stage, ollama, asked)
    not_this_runs(folder, ollama, asked, lambda rows: [*rows, rows[2]], asked[2]["id"])


def test_a_row_the_set_does_not_have_is_refused(stage, ollama, asked):
    folder = a_run_of_six(stage, ollama, asked)
    not_this_runs(folder, ollama, asked, lambda rows: [*rows, {**rows[2], "id": "H9-001"}], "H9-001")


def test_a_row_out_of_order_is_refused(stage, ollama, asked):
    folder = a_run_of_six(stage, ollama, asked)
    not_this_runs(folder, ollama, asked, lambda rows: [rows[0], rows[1], rows[3], rows[2], rows[4], rows[5]], asked[2]["id"], asked[3]["id"])


# ---- a first run to its end, and the second


@pytest.fixture(scope="module")
def all_but_the_thrown(stages, asked, standing, shell):
    """A first run whose 2,800 rows are there, made without a server; what is left to ask is what was thrown out."""
    folder = stages.copy("started", stages.factory.mktemp("all-but-the-thrown") / "data")
    made = making.rows(asked, standing, shell, making.label)
    making.write(folder.at / "runs" / "first" / "rows.jsonl", made)
    return folder


def test_the_first_run_then_asks_what_was_thrown_out_into_a_file_of_its_own(all_but_the_thrown, ollama, asked, tmp_path):
    folder = all_but_the_thrown.copy(tmp_path / "data")
    thrown = making.records(folder.at / "made" / "thrown.jsonl")
    assert 20 < len(thrown) < 400
    before = making.digest(folder.at / "runs" / "first" / "rows.jsonl")
    for n, question in enumerate(thrown):
        ollama.replies[question["question"]] = making.label(question) if n % 3 == 0 else making.miss(question)
    done = folder.ok("run", "first", env=at(ollama))
    assert making.digest(folder.at / "runs" / "first" / "rows.jsonl") == before, "rows that are there are not asked or written again"
    rows = rows_of(folder, file="thrown.jsonl")
    assert [row["id"] for row in rows] == [q["wording"] for q in thrown], "one row for each thrown-out question, under its wording's id"
    assert [row["outcome"] == "right" for row in rows] == [n % 3 == 0 for n in range(len(thrown))]
    assert all(set(row) == FIELDS and row["trial"] is None for row in rows)
    assert ollama.questions()[1:] == [q["question"] for q in thrown], "after the warm-up, only what was thrown out is asked"
    assert not {"right", "missed", "wrong_command"} & set(done.said.replace(":", " ").replace(",", " ").split()), "a run prints no score"
    again = folder.ok("run", "first", env=at(ollama))
    assert again.code == 0 and rows_of(folder, file="thrown.jsonl") == rows, "a whole run given again asks nothing more"


def test_the_second_run_starts_once_the_first_is_whole_and_holds_no_thrown(all_but_the_thrown, ollama, asked, tmp_path):
    folder = all_but_the_thrown.copy(tmp_path / "data")
    folder.ok("run", "first", env=at(ollama))
    ollama.bodies.clear()
    with making.held_at(folder, ollama, asked[2]["question"], "run", "second", env=at(ollama)):
        assert [row["id"] for row in rows_of(folder, "second")] == [asked[0]["id"], asked[1]["id"]]
    doc = json.loads((folder.at / "runs" / "second" / "run.json").read_text(encoding="utf-8"))
    first = json.loads((folder.at / "runs" / "first" / "run.json").read_text(encoding="utf-8"))
    assert doc == {**first, "name": "second", "thrown": None}
    assert not (folder.at / "runs" / "second" / "thrown.jsonl").exists() or rows_of(folder, "second", "thrown.jsonl") == []


def test_a_run_killed_near_its_end_is_taken_up_where_it_stopped(all_but_the_thrown, ollama, asked, tmp_path):
    folder = all_but_the_thrown.copy(tmp_path / "data")
    path = folder.at / "runs" / "first" / "rows.jsonl"
    full = making.records(path)
    making.write(path, full[:-3])
    thrown = making.records(folder.at / "made" / "thrown.jsonl")
    with making.held_at(folder, ollama, thrown[0]["question"], "run", "first", env=at(ollama)):
        got = rows_of(folder)
    assert [row["id"] for row in got] == [q["id"] for q in asked] and without_ms(got[:-3]) == without_ms(full[:-3])
    assert ollama.questions()[1:] == [q["question"] for q in [*asked[-3:], thrown[0]]]


# ---- when a call fails


def test_a_server_that_stops_half_way_costs_no_row(stage, asked):
    folder = stage("started")
    with stand_in.StandIn() as server:
        server.stop_on(asked[6]["question"])
        done = folder.run("run", "first", env=at(server))
        assert done.code == 2, f"exit {done.code}: {done.said[-600:]}"
        assert done.last == f"stop: Ollama stopped answering at {asked[6]['id']}. Start it and give the same command again."
        assert [row["id"] for row in rows_of(folder)] == [q["id"] for q in asked[:6]], "six rows, and none for the question that got no answer"
        server.stop_on(None)
        server.start()
        with making.held_at(folder, server, asked[20]["question"], "run", "first", env=at(server)):
            rows = rows_of(folder)
        assert [row["id"] for row in rows] == [q["id"] for q in asked[:20]]
        assert "no_reply" not in {row["outcome"] for row in rows}


def test_a_call_that_fails_while_the_server_answers_stands_as_no_reply(stage, ollama, asked):
    folder = stage("started")
    ollama.fail_on(asked[2]["question"], "dropped")
    with making.held_at(folder, ollama, asked[5]["question"], "run", "first", env=at(ollama)):
        rows = rows_of(folder)
    assert [row["outcome"] for row in rows] == ["missed", "missed", "no_reply", "missed", "missed"]
    assert (rows[2]["reply"], rows[2]["command"], rows[2]["args"], rows[2]["cut"]) == (None, None, [], False)
    assert ollama.questions().count(asked[2]["question"]) == 1, "a call that was sent is not sent again"


def test_a_reply_cut_off_at_its_limit_is_marked_and_has_no_text(stage, ollama, asked):
    folder = stage("started")
    ollama.fail_on(asked[1]["question"], "cut off")
    with making.held_at(folder, ollama, asked[3]["question"], "run", "first", env=at(ollama)):
        rows = rows_of(folder)
    assert (rows[1]["cut"], rows[1]["reply"], rows[1]["outcome"], rows[1]["command"]) == (True, None, "refused_form", None)
    assert rows[0]["cut"] is False and rows[2]["cut"] is False


def test_a_question_the_lab_does_not_send_is_asked_once_more_and_then_refused(stage, asked):
    folder = stage("started")
    with stand_in.StandIn() as server:
        server.lose_model_after(asked[3]["question"])
        done = folder.run("run", "first", env=at(server))
        assert done.code == 1 and done.last == f"refused: the lab did not send {asked[4]['id']}", f"exit {done.code}: {done.said[-600:]}"
        assert [row["id"] for row in rows_of(folder)] == [q["id"] for q in asked[:4]], "no row for a question that was not sent"
        assert asked[4]["question"] not in server.questions()


# ---- the four scripted routers


ROUTERS = {
    "always none": (lambda q: making.reply_text("none"),
                    {**{g: {"missed": 400} for g in ("H1", "H2", "H3", "H4", "H5", "H6")}, "H7": {"right": 400}}),
    "always the first command, bare": (lambda q: making.reply_text("/downstream"),
                                       {**{g: {"right": 8, "wrong_args": 32, "wrong_command": 360} for g in making.OWN}, "H5": {"wrong_command": 400},
                                        "H7": {"false_route": 400}}),
    "the right command, a made-up argument": (lambda q: making.reply_text(q["command"], [] if q["command"] == "none" else ["made/up.py"]),
                                              {**{g: {"wrong_args": 184, "refused_form": 216} for g in making.OWN}, "H5": {"refused_form": 400},
                                               "H7": {"right": 400}}),
    "the label itself": (making.label, {g: {"right": 400} for g in making.GROUPS}),
}


@pytest.mark.parametrize("name", list(ROUTERS))
def test_a_scripted_router_scores_on_the_whole_set_as_worked_out_by_hand(asked, standing, shell, name):
    labchat = making.part("labchat")
    router, want = ROUTERS[name]
    said = {}
    chat = labchat.Chat(standing, shell, answer=lambda question: said["now"])
    count: dict[str, collections.Counter] = {group: collections.Counter() for group in making.GROUPS}
    for question in asked:
        said["now"] = router(question)
        count[question["group"]][labchat.outcome(question, chat.ask(question))] += 1
    assert {group: dict(got) for group, got in count.items()} == want


def test_plants_passes_on_the_set_and_writes_what_it_was_run_on(stages):
    folder = stages.stage("planted")
    text = (folder.at / "made" / "plants.json").read_text(encoding="utf-8")
    assert '"passed":true' in text
    assert making.digest(folder.at / "made" / "set.jsonl") in text
    for one in making.part("labchat").pins()["files"].values():
        assert one in text
    for count in ('"missed":400', '"wrong_command":360', '"refused_form":216', '"false_route":400'):
        assert count in text, "the routers' counts are in plants.json"


def test_plants_fail_on_a_set_on_which_a_router_does_not_score_as_worked_out(stage, ollama):
    folder = stage("whole")
    made = folder.at / "made"
    asked = making.records(made / "set.jsonl")
    bare = next(q for q in asked if (q["group"], q["command"], q["form"]) == ("H1", "/downstream", "bare"))
    bare["args"] = ["--pr"]  # one of the eight the first command, bare, gets right in this group is now wrong in its arguments
    making.write(made / "set.jsonl", asked)
    used = json.loads((made / "used.json").read_text(encoding="utf-8"))
    (made / "used.json").write_text(making.line({**used, "set_sha256": making.digest(made / "set.jsonl")}), encoding="utf-8")
    done = folder.run("plants")
    assert done.code == 1, f"exit {done.code}: {done.said[-600:]}"
    assert not (made / "plants.json").exists() or '"passed":true' not in (made / "plants.json").read_text(encoding="utf-8")
    refused_before_a_question(folder, ollama, "the plants have not passed on this set, code and lab")


def test_plants_refuses_a_set_that_was_not_closed(stage):
    folder = stage("read")
    done = folder.run("plants")
    assert done.refused(), done.said[-600:]
    assert not (folder.at / "made" / "plants.json").exists() or '"passed":true' not in (folder.at / "made" / "plants.json").read_text()
