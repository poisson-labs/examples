"""The decision: the ending rule, what it refuses, the counts beside it, and a trial of a changed line."""

from __future__ import annotations

import collections
import json
import re

import making
import pytest

DECISION = {"all", "all_needed", "decision", "group_needed", "groups", "lab", "model", "no_reply", "rows", "schema", "set"}


# ---- rows made without a server: every question right, every question wrong, every question with no reply


@pytest.fixture(scope="module")
def made(asked, standing, shell) -> dict[str, dict[str, dict]]:
    return {name: {row["id"]: row for row in making.rows(asked, standing, shell, say)}
            for name, say in (("right", making.label), ("wrong", making.miss), ("none", lambda question: None))}


def first_of(asked, wrong: dict[str, int]) -> set[str]:
    """The ids of the first so many questions of each group."""
    return {f"{group}-{n:03}" for group, count in wrong.items() for n in range(1, count + 1)}


def rows_with(asked, made, *, wrong=(), none=()) -> list[dict]:
    wrong, none = set(wrong), set(none)
    return [made["none" if q["id"] in none else "wrong" if q["id"] in wrong else "right"][q["id"]] for q in asked]


def right_in(asked, made, **right: int) -> list[dict]:
    """Rows with so many right in each group; a group that is not named has all 400 right."""
    return rows_with(asked, made, wrong=first_of(asked, {group: 400 - count for group, count in right.items()}))


def decide(asked, rows):
    return making.part("measure").decide(asked, rows)


def every(count: int) -> dict[str, int]:
    return dict.fromkeys(making.GROUPS, count)


# ---- the ending rule


ENDINGS = [
    ("2,660 with 380 in each", every(380), "ends"),
    ("2,659", {**every(380), "H4": 379}, "goes on"),
    ("2,700 with one group at 359", {"H1": 359, "H2": 391, **dict.fromkeys(("H3", "H4", "H5", "H6", "H7"), 390)}, "goes on"),
    ("all of them", every(400), "ends"),
    ("one group at 360 and the rest whole", {"H5": 360}, "ends"),
    ("one group at 359 and the rest whole", {"H7": 359}, "goes on"),
    ("2,660 with one group at 300", {"H1": 360, "H6": 300}, "goes on"),
    ("none of them", every(0), "goes on"),
]


@pytest.mark.parametrize(("what", "right", "decision"), ENDINGS, ids=[one[0] for one in ENDINGS])
def test_it_ends_at_2660_of_2800_with_360_in_every_group_and_goes_on_otherwise(asked, made, what, right, decision):
    got = decide(asked, right_in(asked, made, **right))
    groups = {**every(400), **right}
    assert got["decision"] == decision
    assert dict(got["groups"]) == groups and got["all"] == sum(groups.values())
    assert (got["all_needed"], got["group_needed"], got["no_reply"]) == (2660, 360, 0)


def test_the_decision_goes_by_the_outcome_of_each_row_and_by_nothing_else(asked, made):
    rows = right_in(asked, made, **every(380))
    slower = [{**row, "ms": 19000, "tokens": None} for row in rows]
    assert decide(asked, slower)["decision"] == "ends"
    kinds = collections.Counter(row["outcome"] for row in rows)
    assert kinds == {"right": 2660, "missed": 120, "false_route": 20}, "what is not right is wrong, whatever its name"


def refusal(asked, rows, words: str) -> None:
    with pytest.raises(ValueError, match=re.escape(words)):
        decide(asked, rows)


def test_a_missing_row_is_refused(asked, made):
    rows = right_in(asked, made)
    refusal(asked, [row for row in rows if row["id"] != "H3-017"], "1 rows are missing, the first is H3-017")
    refusal(asked, [row for row in rows if row["id"] not in ("H6-400", "H2-009", "H2-010")], "3 rows are missing, the first is H2-009")
    refusal(asked, [], "2800 rows are missing, the first is H1-001")


def test_a_row_twice_or_for_no_question_of_the_set_is_refused(asked, made):
    rows = right_in(asked, made)
    refusal(asked, [*rows, rows[1203]], f"rows.jsonl is not this run's: {rows[1203]['id']}")
    refusal(asked, [*rows, {**rows[0], "id": "H8-001"}], "rows.jsonl is not this run's: H8-001")


def test_a_row_moved_to_another_id_is_refused(asked, made):
    rows = right_in(asked, made)
    moved = [({**row, "id": "H2-002"} if row["id"] == "H2-001" else row) for row in rows]
    with pytest.raises(ValueError) as refused:
        decide(asked, moved)
    assert "rows.jsonl is not this run's: H2-002" in str(refused.value) or "1 rows are missing, the first is H2-001" in str(refused.value)


def test_a_row_marked_as_a_trial_is_refused(asked, made):
    rows = right_in(asked, made)
    refusal(asked, [*rows[:900], {**rows[900], "trial": 1}, *rows[901:]], "a trial of a changed text decides nothing")


@pytest.mark.parametrize(("count", "decided"), [(0, True), (14, True), (15, False), (400, False)])
def test_more_than_14_calls_with_no_reply_decide_nothing(asked, made, count, decided):
    none = {q["id"] for q in asked[100::150][:count]} if count < 100 else {q["id"] for q in asked[:count]}
    assert len(none) == count
    rows = rows_with(asked, made, none=none)
    if decided:
        got = decide(asked, rows)
        assert got["no_reply"] == count and got["all"] == 2800 - count and got["decision"] == "ends"
    else:
        refusal(asked, rows, f"{count} calls got no reply; that measures the Mac and not the model")


def test_a_call_with_no_reply_is_wrong_like_any_other(asked, made):
    none = {f"H1-{n:03}" for n in range(1, 15)}
    wrong = first_of(asked, {"H1": 41}) - none
    got = decide(asked, rows_with(asked, made, wrong=wrong, none=none))
    assert got["groups"]["H1"] == 359 and got["decision"] == "goes on" and got["no_reply"] == 14


# ---- the command, on a first run whose rows are there


@pytest.fixture
def run_of(stage, asked, standing, shell):
    """A data folder with a first run of these rows; the thrown-out questions answered as `thrown` says."""

    def make(rows, thrown=making.label, base: str = "started") -> making.Folder:
        folder = stage(base)
        making.write(folder.at / "runs" / "first" / "rows.jsonl", rows)
        lost = making.records(folder.at / "made" / "thrown.jsonl")
        making.write(folder.at / "runs" / "first" / "thrown.jsonl", making.rows(lost, standing, shell, thrown, key="wording"))
        return folder

    return make


def result(folder: making.Folder, name: str):
    path = folder.at / "result" / name
    data = path.read_text(encoding="utf-8")
    assert making.not_canonical(path) == []
    return [json.loads(one) for one in data.splitlines()] if name.endswith(".jsonl") else json.loads(data)


def no_result(folder: making.Folder) -> bool:
    return not (folder.at / "result" / "decision.json").exists()


def test_decide_writes_the_decision(run_of, asked, made):
    folder = run_of(right_in(asked, made, **every(380)))
    done = folder.ok("decide")
    got = result(folder, "decision.json")
    run = json.loads((folder.at / "runs" / "first" / "run.json").read_text(encoding="utf-8"))
    assert set(got) == DECISION
    assert got == {"all": 2660, "all_needed": 2660, "decision": "ends", "group_needed": 360, "groups": every(380), "lab": run["lab"]["version"],
                   "model": run["model"]["digest"], "no_reply": 0, "rows": making.digest(folder.at / "runs" / "first" / "rows.jsonl"),
                   "schema": "lab-chat-model.decision/1", "set": making.digest(folder.at / "made" / "set.jsonl")}
    assert "ends" in done.out and "2660" in done.out.replace(",", ""), "it prints the count beside the decision"


def test_decide_says_goes_on_one_short(run_of, asked, made):
    folder = run_of(right_in(asked, made, **{**every(380), "H4": 379}))
    done = folder.ok("decide")
    assert result(folder, "decision.json")["decision"] == "goes on" and "goes on" in done.out


@pytest.mark.parametrize(("what", "change", "words"), [
    ("a row missing", lambda rows: rows[:1500] + rows[1501:], lambda rows: f"1 rows are missing, the first is {rows[1500]['id']}"),
    ("a row twice", lambda rows: [*rows, rows[7]], lambda rows: f"rows.jsonl is not this run's: {rows[7]['id']}"),
    ("a row for no question of the set", lambda rows: [*rows, {**rows[7], "id": "H8-001"}], lambda rows: "rows.jsonl is not this run's: H8-001"),
    ("a row marked as a trial", lambda rows: [{**rows[0], "trial": 2}, *rows[1:]], lambda rows: "a trial of a changed text decides nothing"),
], ids=lambda one: one if isinstance(one, str) else "")
def test_decide_refuses_and_writes_no_file(run_of, asked, made, what, change, words):
    rows = right_in(asked, made)
    folder = run_of(change(rows))
    done = folder.run("decide")
    assert done.code == 1 and done.last == f"refused: {words(rows)}", f"exit {done.code}: {done.said[-600:]}"
    assert no_result(folder), "a refusal writes no decision"


def test_decide_refuses_a_row_moved_to_another_id(run_of, asked, made):
    rows = right_in(asked, made)
    folder = run_of([({**row, "id": "H2-002"} if row["id"] == "H2-001" else row) for row in rows])
    done = folder.run("decide")
    assert done.code == 1 and done.last in ("refused: rows.jsonl is not this run's: H2-002", "refused: 1 rows are missing, the first is H2-001"), done.said[-600:]
    assert no_result(folder)


def test_decide_refuses_a_run_that_has_no_rows(stage):
    folder = stage("started")
    done = folder.run("decide")
    assert done.code == 1 and done.last == "refused: 2800 rows are missing, the first is H1-001", done.said[-600:]
    assert no_result(folder)


@pytest.mark.parametrize(("count", "decided"), [(14, True), (15, False)])
def test_decide_takes_14_calls_with_no_reply_and_refuses_15(run_of, asked, made, count, decided):
    folder = run_of(rows_with(asked, made, none={q["id"] for q in asked[50::180][:count]}))
    done = folder.run("decide")
    if decided:
        assert done.code == 0 and result(folder, "decision.json")["no_reply"] == 14 and result(folder, "decision.json")["all"] == 2786
    else:
        assert done.code == 1 and done.last == "refused: 15 calls got no reply; that measures the Mac and not the model", done.said[-600:]
        assert no_result(folder)


def test_decide_refuses_the_run_of_a_changed_line(run_of, asked, made):
    folder = run_of(right_in(asked, made))
    path = folder.at / "runs" / "first" / "run.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(making.line({**doc, "line": {"new": "x", "old": "y"}}), encoding="utf-8")
    done = folder.run("decide")
    assert done.code == 1 and done.last == "refused: a trial of a changed text decides nothing", done.said[-600:]
    assert no_result(folder)


def test_the_same_rows_give_the_same_result_files_twice(run_of, asked, made):
    rows = rows_with(asked, made, wrong=first_of(asked, every(13)), none={"H7-399"})
    one, two = run_of(rows), run_of(rows)
    one.ok("decide")
    two.ok("decide", env={"LANG": "tr_TR.UTF-8", "PYTHONHASHSEED": "77"})
    for name in ("counts.json", "decision.json", "misses.jsonl"):
        assert making.digest(one.at / "result" / name) == making.digest(two.at / "result" / name), name


# ---- the counts


MIXED = {"H1": 23, "H2": 5, "H3": 0, "H4": 17, "H5": 40, "H6": 1, "H7": 9}


@pytest.fixture(scope="module")
def counted(stages, asked, made, standing, shell):
    """One decided run with wrong answers in most groups, three calls with no reply, and its counts."""
    folder = stages.copy("started", stages.factory.mktemp("counted") / "data")
    rows = rows_with(asked, made, wrong=first_of(asked, MIXED), none={"H2-400", "H5-399", "H5-400"})
    making.write(folder.at / "runs" / "first" / "rows.jsonl", rows)
    lost = making.records(folder.at / "made" / "thrown.jsonl")
    making.write(folder.at / "runs" / "first" / "thrown.jsonl",
                 making.rows(lost, standing, shell, lambda q: making.label(q) if making.number("thrown right", q["wording"]) % 3 else making.miss(q), key="wording"))
    folder.ok("decide")
    return folder, rows, result(folder, "counts.json")


def test_the_outcomes_add_up_in_every_group_and_command_and_the_groups_to_2800(counted, asked):
    _, rows, counts = counted
    by = {row["id"]: row for row in rows}
    assert set(counts["groups"]) == set(making.GROUPS)
    assert sum(group["asked"] for group in counts["groups"].values()) == 2800
    for name, group in counts["groups"].items():
        mine = [q for q in asked if q["group"] == name]
        want = collections.Counter(by[q["id"]]["outcome"] for q in mine)
        assert group["asked"] == 400 and group["right"] == want["right"]
        assert {k: v for k, v in group["outcomes"].items() if v} == dict(want) and sum(group["outcomes"].values()) == 400
        commands = {q["command"] for q in mine}
        assert set(group["commands"]) >= commands
        for command, got in group["commands"].items():
            its = [q for q in mine if q["command"] == command]
            outcomes = collections.Counter(by[q["id"]]["outcome"] for q in its)
            assert got["asked"] == len(its) and got["right"] == outcomes["right"] and sum(got["outcomes"].values()) == len(its)
            assert {k: v for k, v in got["outcomes"].items() if v} == dict(outcomes)
        assert sum(got["asked"] for got in group["commands"].values()) == 400


def test_the_counts_say_which_set_and_which_rows(counted):
    folder, _, counts = counted
    assert counts["schema"] == "lab-chat-model.counts/1"
    assert counts["set"] == making.digest(folder.at / "made" / "set.jsonl") and counts["rows"] == making.digest(folder.at / "runs" / "first" / "rows.jsonl")
    assert not counts.get("second"), "with no second run the counts hold none"


def names_command(row: dict, command: str) -> bool:
    try:
        return json.loads(row["reply"])["command"] == command
    except (TypeError, ValueError, KeyError):
        return False


def test_command_right_counts_the_replies_that_name_the_labels_command(run_of, asked, made, standing, shell):
    bare = {row["id"]: row for row in making.rows(asked[:400], standing, shell, lambda q: making.reply_text(q["command"]))}
    rows = [bare.get(q["id"], made["right"][q["id"]]) for q in asked]
    folder = run_of(rows)
    folder.ok("decide")
    counts = result(folder, "counts.json")
    by = {row["id"]: row for row in rows}
    for command, got in counts["groups"]["H1"]["commands"].items():
        its = [q for q in asked[:400] if q["command"] == command]
        assert got["command_right"] == len(its) == got["asked"], "the command is named, whatever its arguments"
        assert got["right"] == sum(by[q["id"]]["outcome"] == "right" for q in its)
    assert counts["groups"]["H1"]["commands"]["/where"]["right"] < counts["groups"]["H1"]["commands"]["/where"]["command_right"]
    own = [q for q in asked if q["group"] in making.OWN]
    assert counts["floor"]["model"] == sum(names_command(by[q["id"]], q["command"]) for q in own) == 2000
    assert counts["floor"]["model"] > sum(by[q["id"]]["outcome"] == "right" for q in own), "beside the keyword table stands how often the command was named, not how often all was right"


def test_the_keyword_floor_is_counted_on_the_2000_and_the_two_other_groups_apart(counted, asked):
    labchat = making.part("labchat")
    _, rows, counts = counted
    by = {row["id"]: row for row in rows}
    own = [q for q in asked if q["group"] in making.OWN]
    floor = counts["floor"]
    assert floor["questions"] == len(own) == 2000
    assert floor["keyword_table"] == sum(labchat.floor(q) == q["command"] for q in own)
    assert floor["model"] == sum(names_command(by[q["id"]], q["command"]) for q in own)
    assert set(floor["apart"]) == {"H5", "H7"}
    for group in ("H5", "H7"):
        mine = [q for q in asked if q["group"] == group]
        assert list(floor["apart"][group]) == [sum(labchat.floor(q) == q["command"] for q in mine), sum(names_command(by[q["id"]], q["command"]) for q in mine)]


def test_the_keyword_table_is_asked_with_each_questions_own_list():
    labchat = making.part("labchat")
    text = f"{making.word('floor', 1)} learn verdict?"  # two of the lab's own keywords; the second is on no list of four
    four, eleven = (making.question(text, menu=menu) for menu in ("four", "eleven"))
    assert labchat.floor(four) == "/learn"
    assert labchat.floor(eleven) == "/verdict"
    assert labchat.floor(four) == "/learn", "asking with one list leaves the other as it was"


def test_the_thrown_out_questions_are_counted_apart(counted):
    folder, _, counts = counted
    lost = making.records(folder.at / "made" / "thrown.jsonl")
    rows = {row["id"]: row for row in making.records(folder.at / "runs" / "first" / "thrown.jsonl")}
    for group in making.GROUPS:
        mine = [q for q in lost if q["group"] == group]
        got = counts["thrown"].get(group, {"asked": 0, "right": 0})
        assert got["asked"] == len(mine) and got["right"] == sum(rows[q["wording"]]["outcome"] == "right" for q in mine)
    assert sum(got["asked"] for got in counts["thrown"].values()) == len(lost) > 0


@pytest.mark.parametrize("right", [every(380), {**every(380), "H2": 379}])
def test_thrown_out_questions_all_right_or_all_wrong_move_neither_count_nor_decision(run_of, asked, made, right):
    rows = right_in(asked, made, **right)
    one, two = run_of(rows, thrown=making.label), run_of(rows, thrown=making.miss)
    one.ok("decide")
    two.ok("decide")
    assert making.digest(one.at / "result" / "decision.json") == making.digest(two.at / "result" / "decision.json")
    a, b = result(one, "counts.json"), result(two, "counts.json")
    assert a["groups"] == b["groups"] and a["floor"] == b["floor"]
    lost = len(making.records(one.at / "made" / "thrown.jsonl"))
    assert sum(got["right"] for got in a["thrown"].values()) == lost and sum(got["right"] for got in b["thrown"].values()) == 0


def test_the_pace_is_counted_over_every_call_of_the_first_run(counted):
    folder, rows, counts = counted
    took = sorted(row["ms"] for row in [*rows, *making.records(folder.at / "runs" / "first" / "thrown.jsonl")])
    pace = counts["pace"]
    assert pace["calls"] == len(took)
    assert pace["ms_slowest"] == took[-1] == 20000
    assert took[(len(took) - 1) // 2] <= pace["ms_middle"] <= took[len(took) // 2] and isinstance(pace["ms_middle"], int)


def test_the_misses_are_every_question_that_is_not_right_with_its_reply(counted, asked):
    folder, rows, _ = counted
    misses = result(folder, "misses.jsonl")
    wrong = {row["id"]: row for row in rows if row["outcome"] != "right"}
    assert len(wrong) == sum(MIXED.values()) + 3
    assert sorted(miss["id"] for miss in misses) == sorted(wrong)
    for miss in misses:
        assert miss["reply"] == wrong[miss["id"]]["reply"] and miss["outcome"] == wrong[miss["id"]]["outcome"]
        assert miss["group"] == miss["id"].split("-")[0] and miss["command"] == next(q["command"] for q in asked if q["id"] == miss["id"])


# ---- the first run is the count


@pytest.fixture(scope="module")
def first_and_second(stages, asked, made, standing, shell):
    """A whole first run, and a second run started by the code itself and killed before its first row."""
    folder = stages.copy("started", stages.factory.mktemp("second") / "data")
    making.write(folder.at / "runs" / "first" / "rows.jsonl", right_in(asked, made))
    lost = making.records(folder.at / "made" / "thrown.jsonl")
    making.write(folder.at / "runs" / "first" / "thrown.jsonl", making.rows(lost, standing, shell, making.label, key="wording"))
    server = stages.ollama()
    server.count = 0
    with making.held_at(folder, server, asked[0]["question"], "run", "second", env={"OLLAMA_HOST": server.address}):
        pass
    assert (folder.at / "runs" / "second" / "run.json").exists()
    return folder


def two_runs(first_and_second, tmp_path, first: list[dict], second: list[dict]) -> making.Folder:
    folder = first_and_second.copy(tmp_path / "data")
    making.write(folder.at / "runs" / "first" / "rows.jsonl", first)
    making.write(folder.at / "runs" / "second" / "rows.jsonl", second)
    return folder


def other_text(row: dict) -> dict:
    """The same reply in other bytes: its outcome is the same, its text is not."""
    return {**row, "reply": json.dumps(json.loads(row["reply"]), separators=(",", ":"))}


def test_a_second_run_is_counted_beside_the_first_and_changes_nothing(first_and_second, tmp_path, asked, made):
    first = right_in(asked, made, **every(390))
    changed = {"H1-400": other_text, "H7-399": other_text, "H7-400": lambda row: made["wrong"]["H7-400"]}
    second = [changed.get(row["id"], lambda row: row)(row) for row in first]
    alone = two_runs(first_and_second, tmp_path / "alone", first, first)
    folder = two_runs(first_and_second, tmp_path / "both", first, second)
    alone.ok("decide")
    done = folder.ok("decide")
    counts = result(folder, "counts.json")["second"]
    assert (counts["asked"], counts["replies_differ"], counts["outcomes_differ"], counts["decision"]) == (2800, 3, 1, "ends")
    assert {group: list(counts["groups"].get(group, [0, 0])) for group in making.GROUPS} == {**dict.fromkeys(making.GROUPS, [0, 0]), "H1": [1, 0], "H7": [2, 1]}
    assert making.digest(folder.at / "result" / "decision.json") == making.digest(alone.at / "result" / "decision.json"), "the first run is the count"
    assert result(folder, "decision.json")["all"] == 2730
    assert "lies on the line" not in done.said
    same = result(alone, "counts.json")["second"]
    assert (same["replies_differ"], same["outcomes_differ"]) == (0, 0)


@pytest.mark.parametrize(("first", "second", "says"), [(every(380), {**every(380), "H3": 379}, "goes on"), ({**every(380), "H3": 379}, every(380), "ends")])
def test_a_second_run_that_would_decide_the_other_way_is_said_and_the_first_stands(first_and_second, tmp_path, asked, made, first, second, says):
    folder = two_runs(first_and_second, tmp_path, right_in(asked, made, **first), right_in(asked, made, **second))
    done = folder.ok("decide")
    assert f"the second run would say {says}: the result lies on the line" in done.out.splitlines()
    got = result(folder, "decision.json")
    assert got["decision"] == ("ends" if says == "goes on" else "goes on") and got["all"] == sum(first.values())
    assert got["rows"] == making.digest(folder.at / "runs" / "first" / "rows.jsonl")
    assert result(folder, "counts.json")["second"]["decision"] == says


# ---- a trial of a changed line


MISSES = ["H1-003", "H1-250", "H2-041", "H2-333", "H3-007", "H3-190", "H4-100", "H4-399", "H6-020", "H6-311"]


@pytest.fixture
def ten_misses(run_of, asked, made, ollama, standing, shell):
    """A decided first run with ten misses, and a changed line of the lab's own text for a trial."""
    folder = run_of(rows_with(asked, made, wrong=MISSES))
    folder.ok("decide")
    assert sorted(miss["id"] for miss in result(folder, "misses.jsonl")) == MISSES
    making.part("labchat").Chat(standing, {**shell, "OLLAMA_HOST": ollama.address}).ask(making.question(f"{making.word('line', 0)}?"))
    lines = json.loads(ollama.routes()[0])["messages"][0]["content"].split("\n")
    old = next(one for one in lines if one.startswith("- "))
    line = {"new": f"{old} {making.word('line', 1).capitalize()} {making.word('line', 2)}.", "old": old}
    (folder.at / "line.json").write_text(json.dumps(line), encoding="utf-8")
    ollama.bodies.clear()
    ollama.count = 0
    return folder, line


def mend(server, asked, ids) -> None:
    for question in asked:
        if question["id"] in ids:
            server.replies[question["question"]] = making.label(question)


def test_a_line_that_mends_half_of_the_misses_is_asked_the_misses_alone(ten_misses, ollama, asked):
    folder, line = ten_misses
    mend(ollama, asked, MISSES[:5])
    before = {name: making.digest(folder.at / "result" / name) for name in ("decision.json", "counts.json")}
    folder.ok("run", "line-1", "--line", str(folder.at / "line.json"), env={"OLLAMA_HOST": ollama.address})
    rows = making.records(folder.at / "runs" / "line-1" / "rows.jsonl")
    assert [row["id"] for row in rows] == MISSES, "the misses are asked first, in the set's order, and with five of ten mended nothing more"
    assert all(row["trial"] == 1 for row in rows), "every row of a line's run is marked as a trial"
    assert [row["outcome"] == "right" for row in rows] == [True] * 5 + [False] * 5
    doc = json.loads((folder.at / "runs" / "line-1" / "run.json").read_text(encoding="utf-8"))
    assert doc["line"] == line and doc["name"] == "line-1" and doc["thrown"] is None
    texts = {q["question"]: q["id"] for q in asked}
    sent = [json.loads(body) for body in ollama.routes()]
    of_the_set = [body for body in sent if body["messages"][1]["content"].split("\n")[0].removeprefix("Question: ") in texts]
    assert len(of_the_set) == 10
    for body in of_the_set:
        system = body["messages"][0]["content"].split("\n")
        assert line["new"] in system and line["old"] not in system, "the changed line is sent in place of the old one"
    assert {name: making.digest(folder.at / "result" / name) for name in before} == before, "a line's run changes no result"
    assert folder.ok("decide").code == 0 and making.digest(folder.at / "result" / "decision.json") == before["decision.json"]


def test_a_line_that_mends_more_than_half_goes_on_to_the_rest(ten_misses, ollama, asked):
    folder, _ = ten_misses
    mend(ollama, asked, MISSES[:6])
    rest = next(q for q in asked if q["id"] not in MISSES)
    with making.held_at(folder, ollama, rest["question"], "run", "line-2", "--line", str(folder.at / "line.json"), env={"OLLAMA_HOST": ollama.address}):
        rows = making.records(folder.at / "runs" / "line-2" / "rows.jsonl")
    assert [row["id"] for row in rows] == MISSES and all(row["trial"] == 2 for row in rows)


@pytest.mark.parametrize("what", ["half a line", "two lines", "no line of the text"])
def test_an_old_that_is_not_one_whole_line_of_the_text_is_refused(ten_misses, ollama, what):
    folder, line = ten_misses
    old = {"half a line": line["old"][: len(line["old"]) // 2], "two lines": line["old"] + "\n" + line["old"], "no line of the text": f"- {making.word('line', 3)}."}[what]
    (folder.at / "line.json").write_text(json.dumps({"new": line["new"], "old": old}), encoding="utf-8")
    done = folder.run("run", "line-1", "--line", str(folder.at / "line.json"), env={"OLLAMA_HOST": ollama.address})
    assert done.refused(), f"exit {done.code}: {done.said[-600:]}"
    assert ollama.routes() == [] and not (folder.at / "runs" / "line-1" / "rows.jsonl").exists()
