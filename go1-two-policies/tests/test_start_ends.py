"""How a start ends: every way but a result keeps nothing and keeps its set-aside; a result is whole or not there."""
from __future__ import annotations

import json
import re

import pytest

import made_up
import stand_in

ASIDE = {1: "1.0910", 2: "1.2629", 3: "2.0360"}
STEP_BEFORE = {1: "image", 2: "sealed", 3: "setup"}
KEPT = "Nothing of this start is kept."
WORDS = {
    "limit": "The start reached its time limit.",
    "error": "The start failed in the container: ValueError: made-up",
    "marker": "The start failed in the container: RuntimeError: the volume's commit did not go through",
    "differs": "Stopped in the container: policy v1 differs.",
    "unread": "Stopped in the container: conditions.json could not be read from the public main branch.",
    "holds": "Stopped in the container: start 1 holds condition 27, which is one of the new ones.",
    "contacts": "Stopped in the container: too many contacts in batch 4.",
    "twice": "Stopped in the container: run_batch was compiled twice.",
    "restart": "Modal restarted this start, and the new container stopped itself.",
    "no modal": "The start could not be launched: ConnectionError: Modal could not be reached",
}


def goes_on(n: int) -> str:
    return (f" Its ${ASIDE[n]} stays set aside. {made_up.SECOND_TRY}: "
            f'go1 usage <dollars> "<what happened, and what changed>" --again {n}')


def already(n: int, k: int = 1) -> str:
    return (f"start {n} was already started (start-{n}-try-{k}). {made_up.SECOND_TRY}, with Modal's own figure: "
            f'go1 usage <dollars> "<what happened, and what changed>" --again {n}')


def after_the_first_two(got) -> str:
    """What a start printed after the line on its set-aside and the line on its times."""
    assert got.lines[0].startswith("Start ") and got.lines[1].startswith("Started at "), repr(got)
    return " ".join(" ".join(got.lines[2:]).split())


def of_this_start(w, n: int) -> list[str]:
    return sorted(rel for rel in w.kept() if rel.startswith(f"record/start-{n}"))


CASES = ([(1, end, "half") for end in WORDS if end != "unread"]
         + [(2, end, "half") for end in ("limit", "unread", "restart", "error")]
         + [(3, end, left) for end in WORDS if end != "holds" for left in ("half", "all")]
         + [(n, end, left) for n, left in ((1, "half"), (2, "all"), (3, "half"), (3, "all")) for end in ("ctrl-c", "killed")])


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("n, end, left", CASES)
def test_a_start_that_ends_without_a_result_keeps_nothing_and_keeps_its_set_aside(at, n, end, left):
    w = at(STEP_BEFORE[n])
    before, kept = w.sum(), {k: v for k, v in w.kept().items() if k != "record/ledger.jsonl"}
    got = w.go1("start", n, end=end, left=left)
    if end == "ctrl-c":
        assert got.code == 130 and len(got.lines) == 2 and after_the_first_two(got) == "", repr(got)       # nothing more
    elif end == "killed":
        assert got.code not in (0, 1, 2, 4) and len(got.lines) <= 2, repr(got)
    else:
        assert got.code == 3, repr(got)
        assert after_the_first_two(got) == WORDS[end] + " " + KEPT + goes_on(n)
    # The set-aside stays in full, and nothing of the start is in the folder.
    assert w.sum() == before + made_up.cents(ASIDE[n])
    assert {k: v for k, v in w.kept().items() if k != "record/ledger.jsonl"} == kept
    on_volume = [p for p in w.on_volume() if p.startswith(f"start-{n}-try-1/")]
    if end not in ("no modal", "marker") and n > 1:
        assert len(on_volume) == (2 * made_up.BATCHES[n] + 1 if left == "all" else 2 * (made_up.BATCHES[n] // 2))
    # The next one is refused: each start is started once.
    w.refuses(already(n), "start", n)
    if end in ("ctrl-c", "killed"):
        w.stop_apps()
    w.ok("usage", "0.5000" if n == 1 else "2.5000", "it ended without a result; made-up", "--again", n)
    w.not_refused("start", n)


@pytest.mark.check("the cap")
def test_a_second_try_reads_nothing_of_the_first(at):
    w = at("setup")
    assert w.go1("start", 3, end="limit", left="all").code == 3
    assert f"start-3-try-1/start.json" in w.on_volume()
    w.ok("usage", "2.4323", "start 3 reached its time limit; made-up", "--again", 3)
    asked = len(w.calls())
    w.ok("start", 3, counts={0: {"v1": {"walked": 801, "fell": 50}}})
    read = [c["path"] for c in w.calls()[asked:] if c["call"] == "read_file"]
    assert len(read) == 125 and all(p.startswith("start-3-try-2/") for p in read)
    result = w.js("record/start-3.json")
    assert result["start_id"] == "start-3-try-2"
    text = made_up.ungz(w.get("record/start-3-rollouts.csv.gz"))
    assert made_up.sha(text) == result["rollouts_sha256"]
    assert text == made_up.rollouts_text(made_up.start_3_lines(made_up.start_3_counts({0: {"v1": {"walked": 801, "fell": 50}}})))
    assert w.sum() == 24323 + 20360


# ---- a result is whole or not there

@pytest.mark.plant("the cap")
@pytest.mark.parametrize("n, die", [(3, {"at": "fetch", "count": 1}), (3, {"at": "fetch", "count": 64}), (3, {"at": "fetch", "count": 125}),
                                    (3, {"at": "move", "count": 1}), (2, {"at": "fetch", "count": 35}), (2, {"at": "move", "count": 1})])
def test_a_launcher_killed_before_the_first_move_leaves_nothing_of_the_start(at, n, die):
    w = at(STEP_BEFORE[n])
    kept = {k: v for k, v in w.kept().items() if k != "record/ledger.jsonl"}
    got = w.go1("start", n, die=die)
    assert got.code not in (0, 1, 2, 3, 4), repr(got)
    assert {k: v for k, v in w.kept().items() if k != "record/ledger.jsonl"} == kept
    assert w.git("status", "--porcelain", "--", ".") .split() == ["M", "go1-two-policies/record/ledger.jsonl"]    # the scratch folder is ignored
    w.refuses(already(n), "start", n)


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("n", [3, 2])
def test_a_launcher_killed_between_the_two_moves_leaves_a_rollout_file_that_is_no_result(at, n):
    w = at(STEP_BEFORE[n])
    got = w.go1("start", n, die={"at": "move", "count": 2})
    assert got.code not in (0, 1, 2, 3, 4), repr(got)
    # The rollout file is there, whole; the result is not.
    assert of_this_start(w, n) == [f"record/start-{n}-rollouts.csv.gz"]
    first = made_up.start_3_lines(made_up.start_3_counts()) if n == 3 else made_up.start_2_lines(made_up.start_2_counts())
    assert made_up.ungz(w.get(f"record/start-{n}-rollouts.csv.gz")) == made_up.rollouts_text(first)
    if n == 3:
        got = w.go1("verdict")
        assert (got.code, got.out.strip()) == (1, "Refused: there are no results yet.")
    # It is not a result: the start is refused for its one try, and not as complete or done.
    w.refuses(already(n), "start", n)
    w.ok("usage", "2.4323", "the launcher was killed; made-up", "--again", n)
    change = {0: {"v1": {"walked": 801, "fell": 50}}} if n == 3 else {0: {"v0-a": {"walked": 601}, "v0-b": {"walked": 601}}}
    w.ok("start", n, counts=change)
    result = w.js(f"record/start-{n}.json")
    assert of_this_start(w, n) == [f"record/start-{n}-rollouts.csv.gz", f"record/start-{n}.json"]
    assert result["start_id"] == f"start-{n}-try-2" and result["rollouts_file"] == f"start-{n}-rollouts.csv.gz"
    text = made_up.ungz(w.get(f"record/start-{n}-rollouts.csv.gz"))
    assert made_up.sha(text) == result["rollouts_sha256"] and text != made_up.rollouts_text(first)      # the next try's file replaced it
    if n == 2:
        assert result["result"]["attempt"] == "first"
    assert [p.name for p in (w.folder / ".tmp").rglob("*") if p.is_file()] == [] if (w.folder / ".tmp").exists() else True


@pytest.mark.check("the cap")
@pytest.mark.parametrize("n", [1, 2, 3])
def test_a_result_is_moved_into_place_whole_with_its_record_last(at, n):
    w = at(STEP_BEFORE[n])
    w.ok("start", n)
    result = w.js(f"record/start-{n}.json")
    assert result["start_id"] == f"start-{n}-try-1"
    assert w.get(f"record/start-{n}.json") == made_up.text(result).encode()
    if n == 1:
        assert of_this_start(w, 1) == ["record/start-1.json"] and (result["rollouts_file"], result["rollouts_sha256"]) == (None, None)
        return
    assert of_this_start(w, n) == [f"record/start-{n}-rollouts.csv.gz", f"record/start-{n}.json"]
    raw = w.get(f"record/start-{n}-rollouts.csv.gz")
    lines = made_up.start_3_lines(made_up.start_3_counts()) if n == 3 else made_up.start_2_lines(made_up.start_2_counts())
    assert made_up.ungz(raw) == made_up.rollouts_text(lines)               # every batch of v0, then every batch of v1
    assert (raw[:4], raw[4:8], raw[8]) == (b"\x1f\x8b\x08\x00", b"\0\0\0\0", 2)   # gzip with no name, no time, and its closest packing
    assert result["rollouts_sha256"] == made_up.sha(made_up.rollouts_text(lines)) and result["rollouts_file"] == f"start-{n}-rollouts.csv.gz"
    on_volume = json.loads((w.volume / f"start-{n}-try-1/start.json").read_text())
    assert {k: v for k, v in result.items() if k not in ("rollouts_file", "rollouts_sha256", "result")} == on_volume
    assert [c["path"] for c in w.calls() if c["call"] == "read_file" and f"start-{n}-try-1/" in c["path"] and c["path"].endswith(".npz")] == []
    assert w.get(".gitignore") == b".tmp/\n"


# ---- a start is kept only if every batch is whole and its rollout file passes its check

def not_whole(batches) -> str:
    numbers = "|".join(str(b) for b in batches)
    files = "|".join(f"batch-{b:03d}" for b in batches)
    return (rf"(Batch ({numbers}) on the volume is not whole\.|start-\d-try-1/({files})\.(csv|json) could not be fetched from the volume\.)")


SPOILED = [
    (3, "no record", r"start-3-try-1/start\.json could not be fetched from the volume\."),
    (2, "no record", r"start-2-try-1/start\.json could not be fetched from the volume\."),
    (3, "wrong hash", not_whole([3])), (3, "half a record", not_whole([3])), (3, "another seal", not_whole([3])),
    (3, "another start", not_whole([3])), (3, "left out", not_whole([3])), (3, "swapped", not_whole([2, 4])),
    (3, "row missing", not_whole([5])), (3, "row twice", not_whole([5])), (3, "another seed", not_whole([5])),
    (2, "wrong hash", not_whole([3])), (2, "another seal", not_whole([3])), (2, "left out", not_whole([3])), (2, "swapped", not_whole([2, 4])),
    (2, "row missing", not_whole([12])), (2, "row twice", not_whole([12])), (2, "another seed", not_whole([12])),
    (3, "filler kept", not_whole([60])), (3, "filler copy", not_whole([60])), (2, "filler kept", not_whole([0])), (2, "filler copy", not_whole([0])),
    (3, "a twin", r"The rollout file did not pass its check: [^.]+, at run (v0|v1), condition 3, repeat 206\."),
    (2, "a twin", r"The rollout file did not pass its check: [^.]+, at run (v0-a|v0-b), condition 104, repeat 6\."),
]


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("n, spoil, words", SPOILED)
def test_a_start_whose_files_on_the_volume_are_not_right_has_no_result(at, n, spoil, words):
    w = at(STEP_BEFORE[n])
    kept = {k: v for k, v in w.kept().items() if k != "record/ledger.jsonl"}
    got = w.go1("start", n, spoil=spoil)
    assert got.code == 3, repr(got)
    said = after_the_first_two(got)
    assert said.endswith(" " + KEPT + goes_on(n)) and re.fullmatch(words, said[:-len(" " + KEPT + goes_on(n))]), said
    assert {k: v for k, v in w.kept().items() if k != "record/ledger.jsonl"} == kept
    # It can still be allowed again: there is no result to close it.
    w.refuses(already(n), "start", n)
    w.ok("usage", "2.4323", "its files were not whole; made-up", "--again", n)
    w.not_refused("start", n)


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("n", [2, 3])
def test_the_rollout_file_is_checked_before_a_result_is_worked_out_or_written(at, n):
    w = at(STEP_BEFORE[n])
    got = w.go1("start", n, check="a made-up fault, at run v0, condition 1, repeat 2")
    assert got.code == 3, repr(got)
    assert after_the_first_two(got) == ("The rollout file did not pass its check: a made-up fault, at run v0, condition 1, repeat 2. "
                                        + KEPT + goes_on(n))
    assert of_this_start(w, n) == []
    fetched = [c for c in w.calls() if c["call"] == "read_file" and c["path"].startswith(f"start-{n}-try-1/")]
    assert len(fetched) == 2 * made_up.BATCHES[n] + 1                      # every file was fetched first


def test_the_reader_asks_the_same_check_of_the_rollout_file(at):
    w = at("start-3")
    got = w.go1("verdict", check="a made-up fault, at run v0, condition 1, repeat 2")
    assert (got.code, got.out.strip()) == (1, "Refused: a made-up fault, at run v0, condition 1, repeat 2.")


# ---- what a start that ends with its result prints

def test_start_2_prints_its_three_parts_and_passes_or_fails(at):
    w = at("sealed")
    got = w.ok("start", 2)
    assert got.lines[-2:] == ["Setup check: passed.", "The ledger stands at $2.4039 of $5.0000."]
    assert len(got.lines) >= 7                                             # the two first lines, the three parts, and these two
    w = at("sealed")
    got = w.go1("start", 2, passes=False)
    assert got.code == 4 and got.lines[-2:] == ["Setup check: did not pass.", "The ledger stands at $2.4039 of $5.0000."]
    assert w.js("record/start-2.json")["result"]["passed"] is False


def test_the_marker_names_its_start_and_a_time(at):
    w = at("start-1")
    marker = json.loads((w.volume / "markers/start-1-try-1.json").read_text())
    assert marker == {"container_started_at": stand_in.STARTED_AT[1], "start_id": "start-1-try-1"}
