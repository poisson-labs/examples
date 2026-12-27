"""The same input gives the same bytes on any machine, and every line the code writes has one form."""

from __future__ import annotations

import json

import making
import pytest


# ---- the same bytes twice


def test_the_same_wordings_and_answers_give_the_same_set_twice(stages):
    one, two = stages.stage("whole"), stages.stage("elsewhere")
    for name in ("set.jsonl", "used.json", "thrown.jsonl"):
        assert making.digest(one.at / "made" / name) == making.digest(two.at / "made" / name), f"made/{name} differs between two makings of the same set"


def test_one_letter_changed_in_one_wording_gives_another_hash(stages):
    one, other = stages.stage("whole"), stages.stage("one_letter")
    assert making.digest(one.at / "made" / "set.jsonl") != making.digest(other.at / "made" / "set.jsonl")
    assert making.digest(one.at / "made" / "used.json") != making.digest(other.at / "made" / "used.json")
    changed = [a["id"] for a, b in zip(making.records(one.at / "made" / "set.jsonl"), making.records(other.at / "made" / "set.jsonl"), strict=True) if a != b]
    assert len(changed) == 1, f"one wording was changed, and {len(changed)} questions differ"


def test_close_prints_the_two_hashes(stage):
    folder = stage("read")
    done = folder.ok("close")
    assert making.digest(folder.at / "made" / "set.jsonl") in done.out
    assert making.digest(folder.at / "made" / "used.json") in done.out


def test_the_set_lies_in_the_order_of_groups_and_ids(asked):
    assert [q["id"] for q in asked] == [f"{group}-{n:03}" for group in making.GROUPS for n in range(1, 401)]
    assert [q["group"] for q in asked] == [group for group in making.GROUPS for _ in range(400)]


# ---- lines, hashes and draws


DOCS = [
    {"b": 1, "a": [1, 2, {"z": None, "y": True}]},
    {"text": "zafu \"moke\" \\ bido / naku", "n": 0},
    {"é": "ñandú ĉu – “tiel”", "a": "日本"},
    {"empty": [], "none": None, "nested": {"b": {"d": 1, "c": 2}, "a": ""}},
]


@pytest.mark.parametrize("doc", DOCS)
def test_a_line_has_sorted_keys_no_spaces_and_its_letters_as_they_are(doc):
    made = making.part("files").line(doc)
    assert made == making.line(doc)
    assert made.endswith("\n") and "\n" not in made[:-1] and "\\u" not in made
    assert json.loads(made) == doc


def test_a_line_is_in_one_form_of_unicode():
    two_points = {"word": "zafe\u0301"}  # e and its accent as two code points
    made = making.part("files").line(two_points)
    assert made == '{"word":"zaf\u00e9"}\n'


@pytest.mark.parametrize("doc", [1.5, {"ms": 1180.0}, {"deep": [{"limit": 0.5}]}, [1, 2.0]])
def test_a_line_takes_no_float(doc):
    with pytest.raises((ValueError, TypeError)):
        making.part("files").line(doc)


def test_a_hash_is_the_sha256_of_the_files_bytes(tmp_path):
    path = tmp_path / "one.jsonl"
    path.write_bytes(b'{"a":1}\n')
    assert making.part("files").digest(path) == making.sha(b'{"a":1}\n')
    assert len(making.part("files").digest(path)) == 64


def test_a_number_is_drawn_from_the_one_seed():
    number = making.part("files").number
    assert number() == making.number()
    assert number("H1", "place", 7) == making.number("H1", "place", 7)
    assert number("H1", "place", 7) == number("H1", "place", "7"), "a key is joined as text"
    assert number("a", "b") != number("ab") and number("a", "b") != number("b", "a")
    assert 0 <= number("x") < 2**64


def test_a_number_is_this_number():
    # Worked out apart from the code, so that the seed and the byte order cannot both drift.
    import hashlib

    assert making.part("files").number("read", "ours", 1) == int.from_bytes(hashlib.sha256(b"first-look-1|read|ours|1").digest()[:8], "big")


def test_dealing_sorts_by_the_number_of_each_place():
    dealt = making.part("files").dealt
    things = [f"thing-{i}" for i in range(50)]
    want = [things[i] for i in sorted(range(50), key=lambda i: (making.number("some", "key", i), i))]
    assert dealt(things, "some", "key") == want
    assert dealt(things, "some", "key") == dealt(tuple(things), "some", "key") == dealt(iter(things), "some", "key")
    assert dealt(things, "other", "key") != want
    assert sorted(dealt(things, "some", "key")) == sorted(things)
    assert dealt(["same"] * 4, "k") == ["same"] * 4
    assert dealt([], "k") == []


def test_dealing_goes_by_place_and_not_by_the_thing():
    dealt = making.part("files").dealt
    assert [one[1] for one in dealt([("b", 0), ("a", 1), ("c", 2)], "k")] == [one[1] for one in dealt([("x", 0), ("y", 1), ("z", 2)], "k")]


# ---- every file the code writes


def written_by_the_code(folder: making.Folder):
    at = folder.at
    found = [*at.glob("made/*.jsonl"), *at.glob("made/*.json"), *at.glob("*/read-*.jsonl"), *at.glob("runs/*/*.json"), *at.glob("runs/*/*.jsonl"),
             *at.glob("result/*.json"), *at.glob("result/*.jsonl")]
    assert found
    return found


@pytest.mark.parametrize("name", ["trial_read", "whole", "planted", "started"])
def test_every_line_the_code_writes_has_the_one_form(stages, name):
    folder = stages.stage(name)
    wrong = [fault for path in written_by_the_code(folder) for fault in making.not_canonical(path)]
    assert not wrong, wrong[:5]


def test_a_file_with_one_record_is_one_line(stages):
    for name in ("used.json", "plants.json"):
        data = (stages.stage("planted").at / "made" / name).read_bytes()
        assert data.count(b"\n") == 1 and data.endswith(b"\n")


# ---- a file read back that is not in that form


def a_trial_key(stage):
    """A trial with its first reading answered, and the key file the next command must read back."""
    folder = stage("trial_filled")
    folder.answer("codex")
    key = folder.at / "made" / "key-codex-1.jsonl"
    assert b'"n":1,' in key.read_bytes() and key.read_bytes().count(b"\n") == 8
    return folder, key


def refused_at_the_next_step(folder: making.Folder) -> None:
    done = folder.run("compare", "--by", "codex")
    assert done.refused(), f"a key file that is not as the code wrote it was read without a word: exit {done.code}\n{done.said[-500:]}"
    assert not (folder.at / "made" / "kept-codex.jsonl").exists() or not making.records(folder.at / "made" / "kept-codex.jsonl")


def test_the_key_as_written_is_read_back(stage):
    folder, _ = a_trial_key(stage)
    folder.ok("compare", "--by", "codex")


def test_a_float_in_a_file_read_back_is_refused(stage):
    folder, key = a_trial_key(stage)
    key.write_bytes(key.read_bytes().replace(b'"n":1,', b'"n":1.0,', 1))
    refused_at_the_next_step(folder)


def test_a_carriage_return_in_a_file_read_back_is_refused(stage):
    folder, key = a_trial_key(stage)
    key.write_bytes(key.read_bytes().replace(b"\n", b"\r\n"))
    refused_at_the_next_step(folder)


def test_a_letter_in_two_code_points_in_a_file_read_back_is_refused(stage):
    folder, key = a_trial_key(stage)
    text = key.read_text(encoding="utf-8")
    swapped = text.replace('"swapped":null', '"swapped":null,"z\u0065\u0301":0', 1)
    composed = text.replace('"swapped":null', '"swapped":null,"z\u00e9":0', 1)
    assert swapped != composed
    key.write_text(swapped, encoding="utf-8")
    refused_at_the_next_step(folder)


def test_keys_out_of_order_in_a_file_read_back_are_refused(stage):
    folder, key = a_trial_key(stage)
    lines = key.read_text(encoding="utf-8").split("\n")
    doc = json.loads(lines[0])
    lines[0] = json.dumps({"swapped": doc["swapped"], "question": doc["question"], "n": doc["n"]}, ensure_ascii=False, separators=(",", ":"))
    key.write_text("\n".join(lines), encoding="utf-8")
    refused_at_the_next_step(folder)


def test_a_file_a_model_wrote_may_have_its_keys_in_any_order_and_is_never_rewritten(stage):
    folder = stage("trial_filled")
    key = folder.key("codex")
    said = [{"args": list(key[n]["question"]["args"]), "n": n, "command": key[n]["question"]["command"]} for n in sorted(key, reverse=True)]
    path = folder.at / "codex" / "answers-1-1.jsonl"
    path.write_text("".join(json.dumps(one, indent=None, separators=(", ", ": ")) + "\n" for one in said), encoding="utf-8")
    before = {name: making.digest(folder.at / "codex" / name) for name in ("answers-1-1.jsonl",)} | {"ours/1-H1.jsonl": making.digest(folder.at / "ours" / "1-H1.jsonl")}
    done = folder.ok("compare", "--by", "codex")
    assert "everything is read" in done.said
    assert making.digest(path) == before["answers-1-1.jsonl"]
    assert making.digest(folder.at / "ours" / "1-H1.jsonl") == before["ours/1-H1.jsonl"]
