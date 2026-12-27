"""The reading: what the other model is given, how its answers are compared, and when the making stops."""

from __future__ import annotations

import collections
import json
import re

import making
import pytest

READ = {"extra", "last_answer", "list", "n", "question"}
WRONG = {"/downstream", "/verdict", "/where", "/stats", "/plan", "/fixcheck", "/cloud"}
SET_ORDER = {group: n for n, group in enumerate(making.GROUPS)}


def in_set_order(questions: list[dict]) -> list[dict]:
    return sorted(questions, key=lambda q: (SET_ORDER[q["group"]], q["id"]))


def questions_of(folder: making.Folder, side: str, round_: int | None = None) -> list[dict]:
    return in_set_order([row["question"] for row in folder.key(side, round_).values()])


def reader(said: dict) -> object:
    """A reader that answers the questions of `said` as it says, by slot, and is honest on the rest."""
    return lambda row: said.get(row["question"]["id"]) or making.honest(row)


# ---- the files a reader is given


@pytest.mark.parametrize("side", ["codex", "ours"])
def test_a_reading_file_tells_neither_label_nor_group_and_leaves_the_planted_line_out(stages, side):
    folder = stages.stage("read")
    for round_ in folder.rounds(side):
        key = folder.key(side, round_)
        seen = []
        for path in folder.parts(side, round_):
            text = path.read_text(encoding="utf-8")
            assert making.not_canonical(path) == []
            lines = [json.loads(one) for one in text.splitlines()]
            assert len(lines) <= 100
            for raw, line in zip(text.splitlines(), lines, strict=True):
                assert set(line) == READ, "five fields and no others"
                assert not re.search(r"\bH[1-7]\b", raw), "a group's name"
                question = key[line["n"]]["question"]
                assert line["question"] == question["question"] and line["list"] == question["menu"]
                assert [[name, place] for name, _, place in line["extra"]] == question["more"] and all(isinstance(text, str) and text for _, text, _ in line["extra"])
                if question["planted"] is None:
                    assert line["last_answer"] == question["last"]
                else:
                    planted = question["last"]["names"][question["planted"]]
                    names = [name for at, name in enumerate(question["last"]["names"]) if at != question["planted"]]
                    assert line["last_answer"] == {**question["last"], "names": names} and planted not in raw, "the planted line is left out"
                assert question["wording"] not in raw and f'"{question["id"]}"' not in raw
                seen.append(line["n"])
        assert seen == list(range(1, len(key) + 1)), "n runs on over the parts of a round, 100 lines a part"
        assert [len(making.records(path)) for path in folder.parts(side, round_)][:-1] == [100] * (len(folder.parts(side, round_)) - 1)


@pytest.mark.parametrize(("side", "groups"), [("codex", ("H1",)), ("ours", ("H2", "H3", "H4", "H5", "H6", "H7"))])
def test_a_side_reads_the_groups_the_other_side_wrote_shuffled_by_the_draw(stages, side, groups):
    folder = stages.stage("read")
    key = folder.key(side, 1)
    asked = questions_of(folder, side, 1)
    assert collections.Counter(q["group"] for q in asked) == dict.fromkeys(groups, 400)
    ids = [q["id"] for q in asked]
    assert [key[n]["question"]["id"] for n in sorted(key)] == making.dealt(ids, "read", side, 1)
    later = folder.key(side, 2)
    ids = [q["id"] for q in questions_of(folder, side, 2)]
    assert [later[n]["question"]["id"] for n in sorted(later)] == making.dealt(ids, "read", side, 2)


def test_beside_the_reading_files_lie_the_labs_own_texts_for_the_three_lists(stages, ollama, standing, shell):
    folder = stages.stage("read")
    labchat = making.part("labchat")
    chat = labchat.Chat(standing, {**shell, "OLLAMA_HOST": ollama.address})
    for side in ("codex", "ours"):
        menus = (folder.at / side / "menus.md").read_text(encoding="utf-8")
        assert (folder.at / side / "to-read.md").exists()
        for menu in ("four", "ten", "eleven"):
            ollama.bodies.clear()
            chat.ask(making.question(f"{making.word('menu', menu)}?", menu=menu))
            system = json.loads(ollama.routes()[0])["messages"][0]["content"]
            assert system in menus, f"{side}/menus.md does not hold the lab's text for the list of {menu}"


def test_a_wording_that_names_a_group_is_refused_before_anyone_reads_it(stage):
    folder = stage("trial_written")
    docs = making.records(folder.at / "codex" / "1-H2.jsonl")
    at = next(n for n, doc in enumerate(docs) if doc["command"] == "/learn")
    docs[at] = {**docs[at], "sentences": [f"{making.word('group', 1)} H3 {making.word('group', 2)}?"]}
    folder.put("codex", "1-H2.jsonl", docs)
    folder.ok("check", "--by", "codex")
    done = folder.run("fill", "--for", "ours")
    assert done.code == 1 and re.fullmatch(r"refused: (\S*/)?read-1-1\.jsonl line \d+ tells the label or the group", done.last), f"exit {done.code}: {done.said[-600:]}"
    assert folder.ok("fill", "--for", "codex").code == 0, "the other side's reading is not held up"


# ---- a wording file does not change once it was read


@pytest.mark.parametrize(("side", "name"), [("codex", "ours/1-H1.jsonl"), ("ours", "codex/1-H5.jsonl"), ("ours", "codex/1-planted.jsonl")])
def test_one_letter_changed_after_fill_is_refused(stage, side, name):
    folder = stage("trial_filled")
    path = folder.at / name
    text = path.read_text(encoding="utf-8")
    word = re.search(r"[bdfgjklmnprtvz][aiou][bdfgjklmnprtvz][aiou]", text).group(0)
    path.write_text(text.replace(word, word[:-1] + ("a" if word[-1] != "a" else "i"), 1), encoding="utf-8")
    folder.answer(side)
    done = folder.run("compare", "--by", side)
    if done.code == 0:
        done = folder.run("fill", "--for", side)
    file = name.split("/")[1]
    assert done.code == 1 and re.fullmatch(rf"refused: (\S*/)?{re.escape(file)} was changed after it was read", done.last), f"exit {done.code}: {done.said[-600:]}"


def test_what_one_side_fills_and_compares_changes_no_file_of_the_other(stage):
    folder = stage("trial_written")

    def others(side: str) -> dict[str, str]:
        other = "ours" if side == "codex" else "codex"
        return {name: sha for name, sha in making.tree(folder.at).items() if name.startswith(f"{other}/") or re.search(rf"-{other}(-\d+)?\.jsonl?$", name)}

    for side in ("codex", "ours", "codex"):
        before = others(side)
        folder.ok("fill", "--for", side)
        assert others(side) == before, f"fill for {side} changed a file of the other side"
        if folder.rounds(side) and not (folder.at / side / "answers-1-1.jsonl").exists():
            folder.answer(side)
            folder.ok("compare", "--by", side)
            assert others(side) == before, f"compare by {side} changed a file of the other side"
    assert {path.parent.name for path in folder.at.glob("*/read-*.jsonl")} == {"codex", "ours"}


def test_the_two_sides_rounds_in_either_order_give_the_same_files(stages):
    one, two = stages.stage("whole"), stages.stage("elsewhere")
    names = sorted(name for name in making.tree(one.at) if name.startswith("made/") or "/read-" in name)
    assert names == sorted(name for name in making.tree(two.at) if name.startswith("made/") or "/read-" in name)
    differ = [name for name in names if making.digest(one.at / name) != making.digest(two.at / name)]
    assert differ == [], f"read the other way round, these differ: {differ}"


def test_fill_refuses_while_a_round_is_not_compared(stage):
    folder = stage("trial_filled")
    done = folder.run("fill", "--for", "codex")
    assert done.refused(), done.said[-400:]
    assert folder.rounds("codex") == [1]


# ---- the swapped labels


@pytest.mark.parametrize(("stage_name", "side", "count", "swapped"), [("trial_filled", "codex", 8, 4), ("trial_filled", "ours", 42, 20), ("filled", "codex", 400, 20), ("filled", "ours", 2400, 20)])
def test_the_key_holds_the_wrong_labels_the_draw_gives(stages, stage_name, side, count, swapped):
    folder = stages.stage(stage_name)
    key = folder.key(side, 1)
    assert sorted(key) == list(range(1, count + 1)) and all(set(row) == {"n", "question", "swapped"} for row in key.values())
    asked = questions_of(folder, side, 1)
    drawn = set(making.dealt([q["id"] for q in asked], "swap", side, 1)[:swapped])
    got = {row["question"]["id"]: row["swapped"] for row in key.values() if row["swapped"] is not None}
    assert set(got) == drawn and len(got) == swapped == min(20, (count + 1) // 2)
    by_id = {q["id"]: q for q in asked}
    for slot, wrong in got.items():
        assert wrong == (["/doctor", []] if by_id[slot]["command"] in WRONG else ["/downstream", []])
        assert wrong[0] != by_id[slot]["command"]


def test_an_honest_reader_agrees_with_no_wrong_label_and_no_question_is_lost(stage):
    folder = stage("filled_codex")
    key = folder.answer("codex")
    done = folder.ok("compare", "--by", "codex")
    assert "everything is read" in done.said
    kept = {q["id"] for q in folder.made("kept-codex.jsonl")}
    swapped = {row["question"]["id"] for row in key.values() if row["swapped"] is not None}
    assert len(kept) == 400 and len(swapped) == 20 and swapped <= kept, "the swapped ones are judged on their own label like the rest"
    assert folder.made("thrown-codex.jsonl") == []


@pytest.mark.parametrize("agree", [1, 2])
def test_a_reading_that_agrees_with_a_wrong_label_is_not_used(stage, agree):
    folder = stage("filled_codex")
    key = folder.key("codex")
    given = [row for row in key.values() if row["swapped"] is not None][:agree]
    said = {row["question"]["id"]: (row["swapped"][0], row["swapped"][1]) for row in given}
    folder.answer("codex", reader(said))
    done = folder.run("compare", "--by", "codex")
    assert done.code == 1 and done.last == f"refused: the reading agreed with {agree} of 20 wrong labels; a fresh reader answers these files again", done.said[-600:]
    for name in ("kept-codex.jsonl", "thrown-codex.jsonl"):
        assert not (folder.at / "made" / name).exists() or folder.made(name) == [], "nothing of the round is used"
    folder.answer("codex")
    assert "everything is read" in folder.ok("compare", "--by", "codex").said, "a fresh reader answers the same files"


def test_a_wrong_label_is_agreed_with_by_the_labs_parsing_too(stage):
    folder = stage("trial_filled")
    key = folder.key("ours")
    one = next(row for row in key.values() if row["swapped"] == ["/doctor", []])
    folder.answer("ours", reader({one["question"]["id"]: ("/doctor", [])}))
    done = folder.run("compare", "--by", "ours")
    assert done.code == 1 and done.last == "refused: the reading agreed with 1 of 20 wrong labels; a fresh reader answers these files again", done.said[-600:]


# ---- kept, or thrown out with its reason


def test_only_an_answer_that_is_the_label_by_the_labs_parsing_is_kept(stage):
    folder = stage("trial_filled")
    by = {(q["group"], q["command"], q["form"]): q for q in questions_of(folder, "ours")}
    topic = next(q for q in by.values() if q["group"] == "H7")
    where, part, path, number = by["H2", "/where", "scenario_change"], by["H2", "/downstream", "part"], by["H6", "/downstream", "file"], by["H4", "/verdict", "number"]
    thrown = {
        by["H2", "/learn", "bare"]["id"]: (("two fit", []), "two fit"),
        by["H2", "/cloud", "bare"]["id"]: (("none", []), "said none"),
        topic["id"]: (("/help", []), "said a command"),
        by["H2", "/verdict", "bare"]["id"]: (("/stats", []), "another command"),
        by["H2", "/stats", "number"]["id"]: (("/stats", ["--loudly"]), "a form the lab refuses"),
        where["id"]: (("/where", [where["args"][0]]), "other arguments"),
    }
    kept = {
        part["id"]: ("/downstream", [part["args"][1]]),
        path["id"]: ("/downstream", ["./" + path["args"][1]]),
        number["id"]: ("/verdict", ["#" + number["args"][0]]),
    }
    folder.answer("ours", reader({**{slot: said for slot, (said, _) in thrown.items()}, **kept}))
    done = folder.ok("compare", "--by", "ours")
    assert re.search(r"round 1: 36 kept, 6 thrown out; \d+ to read again", done.said), done.said[-400:]
    got = {q["id"]: q for q in folder.made("thrown-ours.jsonl")}
    assert set(got) == set(thrown)
    for slot, (said, why) in thrown.items():
        record = got[slot]
        assert (record["why"], record["said"], record["reader"], record["round"]) == (why, [said[0], said[1]], "ours", 1)
        assert {k: v for k, v in record.items() if k not in ("reader", "round", "said", "why")} == next(q for q in by.values() if q["id"] == slot)
    held = {q["id"]: q for q in folder.made("kept-ours.jsonl")}
    assert len(held) == 36 and all(q["why"] == "same" and q["reader"] == "ours" and q["round"] == 1 for q in held.values())
    for slot, said in kept.items():
        assert held[slot]["said"] == [said[0], said[1]], "the answer is kept as it was given"
    assert [q["id"] for q in folder.made("kept-ours.jsonl")] == [q["id"] for q in in_set_order(list(held.values()))]


# ---- every n is answered once


def answers(folder: making.Folder, side: str = "codex") -> tuple[list[dict], object]:
    folder.answer(side)
    path = folder.at / side / "answers-1-1.jsonl"
    return making.records(path), lambda docs: folder.put(side, "answers-1-1.jsonl", docs)


@pytest.mark.parametrize(("what", "change", "words"), [
    ("missing", lambda docs: [one for one in docs if one["n"] != 3], "3 missing"),
    ("twice", lambda docs: [*docs, next(one for one in docs if one["n"] == 5)], "5 twice"),
    ("unknown", lambda docs: [*docs, {"n": 99, "command": "none", "args": []}], "99 unknown"),
])
def test_an_n_missing_twice_or_unknown_is_refused(stage, what, change, words):
    folder = stage("trial_filled")
    docs, put = answers(folder)
    put(change(docs))
    done = folder.run("compare", "--by", "codex")
    assert done.code == 1 and re.fullmatch(rf"refused: (\S*/)?answers-1-1\.jsonl: {words}", done.last), f"exit {done.code}: {done.said[-600:]}"
    assert not (folder.at / "made" / "kept-codex.jsonl").exists() or folder.made("kept-codex.jsonl") == []
    put(docs)
    assert folder.ok("compare", "--by", "codex").code == 0


def test_an_answer_file_that_is_not_there_is_refused(stage):
    folder = stage("trial_filled")
    done = folder.run("compare", "--by", "codex")
    assert done.code == 1 and re.fullmatch(r"refused: (\S*/)?answers-1-1\.jsonl: \d+ missing", done.last), done.said[-600:]


def test_the_answers_may_come_in_any_order(stage):
    folder = stage("trial_filled")
    docs, put = answers(folder)
    put(docs[::-1])
    assert "everything is read" in folder.ok("compare", "--by", "codex").said


def test_a_round_compared_before_is_refused(stage):
    folder = stage("trial_read")
    before = making.tree(folder.at / "made")
    done = folder.run("compare", "--by", "codex")
    assert done.refused(), done.said[-400:]
    assert making.tree(folder.at / "made") == before


# ---- what stops the making


def first_of(asked: list[dict], count: int, command: str | None = None, group: str | None = None) -> list[str]:
    return [q["id"] for q in asked if (command is None or q["command"] == command) and (group is None or q["group"] == group)][:count]


def stopped(done: making.Done, count: int, limit: int) -> None:
    assert done.code == 1 and re.fullmatch(rf"stop: {count} of .+ were thrown out, and the limit is {limit}", done.last), f"exit {done.code}: {done.said[-600:]}"


def not_stopped(done: making.Done, kept: int, thrown: int, round_: int = 1) -> None:
    assert done.code == 0 and re.search(rf"round {round_}: {kept} kept, {thrown} thrown out; \d+ to read again", done.said), f"exit {done.code}: {done.said[-600:]}"
    assert "stop:" not in done.said


def spread(asked: list[dict], each: int, more: int = 0) -> list[str]:
    """So many of each of the eleven commands, and some more of the last: no command near a limit of its own."""
    ids = [slot for command in sorted({q["command"] for q in asked}) for slot in first_of(asked, each, command)]
    return ids + [q["id"] for q in asked if q["id"] not in ids and q["command"] == "/keys"][:more]


def test_55_thrown_out_in_a_group_do_not_stop_it_and_a_slots_second_question_does_not_count(stage):
    folder = stage("filled_codex")
    lost = spread(questions_of(folder, "codex"), 5)
    assert len(lost) == 55
    folder.answer("codex", making.throwing(lost))
    not_stopped(folder.run("compare", "--by", "codex"), 345, 55)
    folder.ok("fill", "--for", "codex")
    assert len(folder.key("codex", 2)) == 55
    folder.answer("codex", making.throwing(lost[:3]))
    not_stopped(folder.run("compare", "--by", "codex"), 52, 3, round_=2)


def test_56_thrown_out_in_a_group_stop_it(stage):
    folder = stage("filled_codex")
    lost = spread(questions_of(folder, "codex"), 5, more=1)
    assert len(lost) == 56
    folder.answer("codex", making.throwing(lost))
    stopped(folder.run("compare", "--by", "codex"), 56, 56)


def test_28_thrown_out_for_one_command_do_not_stop_it(stage):
    folder = stage("filled_codex")
    folder.answer("codex", making.throwing(first_of(questions_of(folder, "codex"), 28, "/verdict")))
    not_stopped(folder.run("compare", "--by", "codex"), 372, 28)


def test_29_thrown_out_for_one_command_over_both_sides_groups_stop_it(stage):
    folder = stage("filled")
    folder.answer("codex", making.throwing(first_of(questions_of(folder, "codex"), 14, "/verdict")))
    not_stopped(folder.run("compare", "--by", "codex"), 386, 14)
    ours = questions_of(folder, "ours")
    folder.answer("ours", making.throwing([*first_of(ours, 8, "/verdict", "H2"), *first_of(ours, 7, "/verdict", "H6")]))
    stopped(folder.run("compare", "--by", "ours"), 29, 29)


def test_30_thrown_out_for_downstream_do_not_stop_it_and_31_do(stage):
    folder = stage("filled_codex")
    asked = questions_of(folder, "codex")
    folder.answer("codex", making.throwing(first_of(asked, 30, "/downstream")))
    not_stopped(folder.run("compare", "--by", "codex"), 370, 30)
    folder = stage("filled_codex")
    folder.answer("codex", making.throwing(first_of(asked, 31, "/downstream")))
    stopped(folder.run("compare", "--by", "codex"), 31, 31)


def test_the_made_up_commands_and_the_topics_have_no_limit_of_their_own(stage):
    folder = stage("filled")
    ours = questions_of(folder, "ours")
    lost = [*first_of(ours, 55, group="H5"), *first_of(ours, 55, group="H7")]
    folder.answer("ours", making.throwing(lost))
    not_stopped(folder.run("compare", "--by", "ours"), 2290, 110)


@pytest.mark.parametrize(("count", "stops"), [(10, False), (11, True)])
def test_the_trial_stops_at_11_of_its_50(stage, count, stops):
    folder = stage("trial_filled")
    folder.answer("codex", making.throwing(first_of(questions_of(folder, "codex"), 3)))
    not_stopped(folder.run("compare", "--by", "codex"), 5, 3)
    ours = [q for q in questions_of(folder, "ours") if q["command"] != "/downstream"]
    folder.answer("ours", making.throwing([q["id"] for q in ours[:: len(ours) // (count - 3)]][: count - 3]))
    done = folder.run("compare", "--by", "ours")
    if stops:
        stopped(done, 11, 11)
    else:
        not_stopped(done, 35, 7)
