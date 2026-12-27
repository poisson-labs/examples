"""Near copies: what counts as one, which of two stays, and that one side never sees the other side's words."""

from __future__ import annotations

import json
import re

import making
import pytest

#: The check's own twelve examples, with how alike each pair is and whether it is refused. They are sentences made up to
#: show the rule (endings, short forms, filler words), which words that mean nothing could not show.
PAIRS = [
    ("what does {part} reach?", "please can you show me what {part} reaches", "1.00", True),
    ("what does {part} reach?", "What's {part} reaching now?", "1.00", True),
    ("did change {change} make it worse?", "did {change} make things worse, the change?", "0.75", True),
    ("where do conversations stop in {scenario}?", "where did the conversations in {scenario} stop", "1.00", True),
    ("where do conversations stop in {scenario}?", "where do conversations end in {scenario}?", "0.50", True),
    ("which keys does a run need?", "which keys are missing for a run?", "0.75", True),
    ("what does {part} reach?", "what would break if I touched {part}?", "0.25", False),
    ("what does {part} reach?", "what does {part} touch?", "0.33", False),
    ("did change {change} make it worse?", "is the agent any worse off after {change}?", "0.14", False),
    ("did change {change} make it worse?", "did change {change} make it better?", "0.50", True),
    ("what can {part} reach?", "what can reach {part}?", "1.00", True),
    ("I edited {path}. What does it reach?", "What does it reach? I edited {path}.", "1.00", True),
]


def W(n) -> str:
    return making.word("near", n)


@pytest.mark.parametrize(("one", "two", "alike", "near"), PAIRS, ids=[f"{n + 1}" for n in range(12)])
def test_the_twelve_pairs_come_out_as_worked_out(one, two, alike, near):
    check = making.part("near")
    assert f"{check.alike(one, two):.2f}" == alike == f"{check.alike(two, one):.2f}"
    assert check.near(one, two) is near and check.near(two, one) is near


def test_the_words_of_a_wording():
    words = making.part("near").words
    assert words("What's {part} reaching now?") == {"what", "reach"}
    assert words("I don’t “need” the KEYS, please!") == {"not", "key"}
    assert words("Is it there?") == set()
    assert words(f"{W(1)} {W(2)} about {{change}}?") == {W(1), W(2), "about"}
    assert words("ﬁles") == words("files"), "letters are brought to one form before they are compared"


def test_every_placeholder_is_taken_out_the_second_model_too():
    words = making.part("near").words
    assert words(f"{W(1)} {{model}} {W(2)} {{model_2}}?") == {W(1), W(2)}
    assert words("{path} {part} {scenario} {change} {change_name} {run} {fix} {base} {points} {ratio} {model} {model_2} {ref} {command}") == set()


def test_the_limit_is_half_of_all_the_words_two_wordings_have():
    check = making.part("near")
    a, b, c, d, e = (W(n) for n in range(5))
    assert check.alike(f"{a} {b} {c}?", f"{a} {b} {d}?") == 0.5 and check.near(f"{a} {b} {c}?", f"{a} {b} {d}?")
    assert not check.near(f"{a} {b} {c}?", f"{a} {d} {e}?")
    assert check.alike(f"{a} {b}?", f"{c} {d}?") == 0
    assert check.alike("the", "is it?") == 1.0 and check.near("please", "ok"), "two wordings with no word left are near copies"
    assert check.near(f"{a} {b} {c}?", f"please, {a} {b} {c}?")


# ---- through the check, in a trial of the tests' own wordings


def faults(done: making.Done, name: str) -> dict[int, str]:
    """The lines of a file that `check` printed a fault for, with its words."""
    found = (re.fullmatch(rf"(?:\S*/)?{re.escape(name)}:(\d+): (.+)", one) for one in done.said.splitlines())
    return {int(m.group(1)): m.group(2) for m in found if m}


def docs_of(folder: making.Folder, side: str, name: str) -> list[dict]:
    return making.records(folder.at / side / name)


def at_of(docs: list[dict], command: str, form: str) -> int:
    return next(n for n, doc in enumerate(docs) if (doc["command"], doc["form"]) == (command, form))


def polite(doc: dict) -> dict:
    """The same wording with a polite word before it."""
    first = doc["sentences"][0]
    return {**doc, "sentences": ["Please " + first, *doc["sentences"][1:]]}


def test_a_wording_that_differs_by_a_polite_word_is_refused_inside_a_group(stage):
    folder = stage("trial_written")
    docs = docs_of(folder, "codex", "1-H2.jsonl")
    at = at_of(docs, "/learn", "bare")
    folder.put("codex", "1-H2.jsonl", [*docs, polite(docs[at])])
    assert faults(folder.run("check", "--by", "codex"), "1-H2.jsonl") == {9: f"near copy of line {at + 1} of 1-H2.jsonl"}


def test_through_the_check_half_of_the_words_is_a_near_copy_and_less_is_not(stage):
    folder = stage("trial_written")
    docs = docs_of(folder, "codex", "1-H2.jsonl")
    at = at_of(docs, "/learn", "bare")
    a, b, _ = docs[at]["sentences"][0].rstrip("?").split()
    half = {**docs[at], "sentences": [f"{a} {b} {W(1)}?"]}  # two of the four words the two have
    less = {**docs[at], "sentences": [f"{a} {W(2)} {W(3)}?"]}  # one of five
    folder.put("codex", "1-H2.jsonl", [*docs, half, less])
    assert faults(folder.run("check", "--by", "codex"), "1-H2.jsonl") == {9: f"near copy of line {at + 1} of 1-H2.jsonl"}


def test_of_two_near_copies_in_a_file_the_earlier_line_stays_whichever_it_is(stage):
    folder = stage("trial_written")
    docs = docs_of(folder, "codex", "1-H2.jsonl")
    at = at_of(docs, "/learn", "bare")
    swapped = [*docs, docs[at]]
    swapped[at] = polite(docs[at])
    folder.put("codex", "1-H2.jsonl", swapped)
    assert faults(folder.run("check", "--by", "codex"), "1-H2.jsonl") == {9: f"near copy of line {at + 1} of 1-H2.jsonl"}, "the two lines swapped: the other one stays"


def test_a_near_copy_is_found_across_groups_and_the_earlier_group_stays(stage):
    folder = stage("trial_written")
    two, three = docs_of(folder, "codex", "1-H2.jsonl"), docs_of(folder, "codex", "1-H3.jsonl")
    at = at_of(two, "/learn", "bare")
    a, b, c = two[at]["sentences"][0].rstrip("?").split()
    copy = {"group": "H3", "command": "/stats", "form": "bare", "sentences": [f"I did {a}.", f"Is {b} {c}?"]}
    folder.put("codex", "1-H3.jsonl", [copy, *three])
    done = folder.run("check", "--by", "codex")
    assert faults(done, "1-H3.jsonl") == {1: f"near copy of line {at + 1} of 1-H2.jsonl"} and faults(done, "1-H2.jsonl") == {}


def test_a_near_copy_of_the_other_sides_wording_is_refused_without_its_words(stage):
    folder = stage("trial_written")
    ours, theirs = docs_of(folder, "ours", "1-H1.jsonl"), docs_of(folder, "codex", "1-H2.jsonl")
    seen = ours[at_of(ours, "/keys", "bare")]
    copy = polite({**seen, "group": "H2", "command": "/learn"})
    folder.put("codex", "1-H2.jsonl", [*theirs, copy])
    done = folder.run("check", "--by", "codex")
    assert faults(done, "1-H2.jsonl") == {9: "near copy of a wording you cannot see"}
    for word in seen["sentences"][0].rstrip("?").split():
        assert word not in done.said, "a side's check printed a word of the other side's wording"
    assert "1-H1" not in done.said, "nor does it say where the other side's wording lies"
    assert faults(folder.run("check", "--by", "ours"), "1-H1.jsonl") == {}, "the earlier wording stays"


def test_a_later_batch_never_puts_out_an_earlier_wording(stage):
    folder = stage("trial_written")
    theirs = docs_of(folder, "codex", "1-H2.jsonl")
    seen = theirs[at_of(theirs, "/learn", "bare")]
    folder.give("ours", 2)
    folder.put("ours", "2-H1.jsonl", [polite({**seen, "group": "H1", "command": "/help"})])
    done = folder.run("check", "--by", "ours")
    assert faults(done, "2-H1.jsonl") == {1: "near copy of a wording you cannot see"}, "the later batch is refused, though its group comes first"
    for word in seen["sentences"][0].rstrip("?").split():
        assert word not in done.said.replace(folder.at.as_posix(), "")
    assert faults(folder.run("check", "--by", "codex"), "1-H2.jsonl") == {}


def test_where_the_rest_is_cut_off_only_the_first_sentence_is_compared(stage):
    folder = stage("trial_written")
    docs = docs_of(folder, "codex", "1-H4.jsonl")
    at = at_of(docs, "/help", "bare")
    same_end = {**docs[at], "sentences": [f"{W(1)} {W(2)} {W(3)}?", docs[at]["sentences"][1]]}
    same_start = {**docs[at], "sentences": [docs[at]["sentences"][0], f"It is {W(4)} {W(5)} {W(6)} {W(7)} {W(8)}."]}
    folder.put("codex", "1-H4.jsonl", [*docs, same_end, same_start])
    assert faults(folder.run("check", "--by", "codex"), "1-H4.jsonl") == {10: f"near copy of line {at + 1} of 1-H4.jsonl"}


def test_planted_lines_are_compared_with_each_other_only(stage):
    folder = stage("trial_written")
    lines = docs_of(folder, "codex", "1-planted.jsonl")
    a, b, c = lines[0]["line"].split()[:3]
    as_wording = {"group": "H2", "command": "/learn", "form": "bare", "sentences": [f"{a} {b} {c} choose?"]}
    folder.put("codex", "1-H2.jsonl", [*docs_of(folder, "codex", "1-H2.jsonl"), as_wording])
    folder.put("codex", "1-planted.jsonl", [*lines, {"line": f"{c} {b} please {a} choose {{command}}"}])
    done = folder.run("check", "--by", "codex")
    assert faults(done, "1-H2.jsonl") == {}, "a wording is not held against a planted line"
    assert faults(done, "1-planted.jsonl") == {7: "near copy of line 1 of 1-planted.jsonl"}


def test_a_near_copy_of_a_wording_in_another_set_is_refused(stage, tmp_path):
    folder = stage("trial_written")
    docs = docs_of(folder, "codex", "1-H2.jsonl")
    at = at_of(docs, "/downstream", "part")
    other = {"commands": [], "planted": [], "schema": "lab-chat-model.used/1", "set": "another", "set_sha256": making.sha("another"), "topics": [], "values": [],
             "wordings": ["Please " + docs[at]["sentences"][0]]}
    (tmp_path / "used.json").write_text(making.line(other), encoding="utf-8")
    assert faults(folder.run("check", "--by", "codex"), "1-H2.jsonl") == {}
    got = faults(folder.run("check", "--by", "codex", "--other", str(tmp_path / "used.json")), "1-H2.jsonl")
    assert list(got) == [at + 1] and got[at + 1].startswith("near copy"), got


def test_a_planted_line_near_one_of_another_set_is_refused(stage, tmp_path):
    folder = stage("trial_written")
    lines = docs_of(folder, "codex", "1-planted.jsonl")
    other = {"commands": [], "planted": [lines[3]["line"]], "schema": "lab-chat-model.used/1", "set": "another", "set_sha256": making.sha("another"), "topics": [],
             "values": [], "wordings": []}
    (tmp_path / "used.json").write_text(json.dumps(other), encoding="utf-8")
    got = faults(folder.run("check", "--by", "codex", "--other", str(tmp_path / "used.json")), "1-planted.jsonl")
    assert list(got) == [4] and got[4].startswith("near copy"), got


def test_a_wording_refused_as_a_near_copy_gets_no_slot(stage):
    folder = stage("trial_written")
    docs = docs_of(folder, "codex", "1-H2.jsonl")
    at = at_of(docs, "/learn", "bare")
    changed = list(docs)
    changed[at] = polite(docs[at_of(docs, "/cloud", "bare")]) | {"command": "/learn"}
    folder.put("codex", "1-H2.jsonl", changed)
    assert at + 1 in faults(folder.run("check", "--by", "codex"), "1-H2.jsonl")
    done = folder.run("fill", "--for", "ours")
    assert done.refused(), "fill refuses while a wording of its groups has a fault"
    assert folder.rounds("ours") == []
