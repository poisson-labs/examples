"""One command at a time, and each file read once.

A second `go1 image`, `start`, `seal` or `usage` of the same user on the same computer is refused while one runs, from
any clone. A file changed under a running command is not what the ledger or the container is told. The second command
and the changed file are made by meanwhile.py, at one moment of the first command.
"""
from __future__ import annotations

import shutil
import struct

import pytest

import made_up
import meanwhile
import world

ONE = "another go1 command of yours is still running on this computer. One runs at a time: wait for it to end, then run this again."


def runs(w) -> list[str]:
    """The starts the stand-in was asked to run, in order."""
    return [c["start_id"] for c in w.calls() if c["call"] == "run"]


def turned_away(step: dict) -> None:
    assert step["code"] == 1 and step["said"] == world.refusal(ONE), step


# ---- a second command while one runs

def test_a_figure_and_a_second_start_3_are_refused_while_start_3_runs(at):
    w = at("setup")
    w.stop_apps()
    w.ok("usage", "2.9000", "made-up")
    beside = [{"go1": ["usage", "2.9000", "made-up", "--again", 3]}, {"go1": ["start", 3]}]
    got, steps = meanwhile.go1(w, {"at": "run", "do": beside}, "start", 3)
    assert got.code == 0, repr(got)
    assert len(steps) == 2
    for step in steps:
        turned_away(step)
    assert [r for r in runs(w) if r.startswith("start-3")] == ["start-3-try-1"]
    assert [(x["kind"], x.get("start_id")) for x in w.ledger()[-2:]] == [("usage", None), ("set-aside", "start-3-try-1")]
    assert w.sum() == 29000 + 20360              # under the cap: the figure, and start 3 once


def test_a_second_clone_meets_the_same_lock(at):
    w = at("image")
    other = w.root / "clone-b"
    shutil.copytree(w.here, other, symlinks=True)
    before = (other / world.NAME / "record" / "ledger.jsonl").read_bytes()
    got, steps = meanwhile.go1(w, {"at": "run", "do": [{"go1": ["start", 1], "folder": str(other / world.NAME)}]}, "start", 1)
    assert got.code == 0, repr(got)
    turned_away(steps[0])
    assert runs(w) == ["start-1-try-1"]             # asked for once, not once from each clone
    assert (other / world.NAME / "record" / "ledger.jsonl").read_bytes() == before


@pytest.mark.parametrize("first, moment, second, step", [
    (("image",), "build", ("image",), "records"),
    (("seal",), "read_volume", ("usage", "1.2000", "made-up"), "start-1"),
    (("usage", "1.2000", "made-up"), "list_apps", ("seal",), "start-1"),
    (("start", 1, "--record", "mine"), "run", ("start", 1, "--record", "mine"), "end"),
])
def test_each_command_on_modal_holds_the_lock_from_its_first_question(at, first, moment, second, step):
    w = at(step)
    if w.apps():
        w.stop_apps()
    got, steps = meanwhile.go1(w, {"at": moment, "do": [{"go1": list(second)}]}, *first)
    assert got.code == 0, repr(got)
    turned_away(steps[0])


def test_an_image_built_on_a_ledger_that_was_taken_away_meanwhile_does_not_write_into_another(at):
    w = at("records")
    got, _ = meanwhile.go1(w, {"at": "build", "do": [{"remove": "record/ledger.jsonl"}]}, "image")
    assert got.code == 3, repr(got)
    assert " ".join(got.out.split()).endswith("The image was built, and the ledger did not take its line: the ledger changed while this command was checking "
                                              "it. Look at record/ledger.jsonl, then run the command again. Its $0.0900 stays set aside."), repr(got)
    assert w.get("record/ledger.jsonl") in (None, b"")          # no line that says built, without the set-aside it names


def test_a_command_that_spends_nothing_takes_no_lock(at):
    w = at("end")
    got, steps = meanwhile.go1(w, {"at": "run", "do": [{"go1": ["verdict"]}]}, "start", 1, "--record", "mine")
    assert got.code == 0 and steps[0]["code"] == 0 and "Same as the stored verdict: yes." in steps[0]["out"], (repr(got), steps)


def test_a_killed_command_frees_the_lock(at):
    w = at("setup")
    assert w.go1("start", 3, end="killed").code not in (0, 1, 2, 3, 4)
    w.stop_apps()
    w.ok("usage", "2.4323", "the launcher was killed; made-up", "--again", 3)
    w.ok("start", 3)


# ---- what is kept is one try's own

def test_the_lock_is_held_to_the_last_file_and_the_result_is_the_first_tries_own(at):
    w = at("setup")
    w.stop_apps()
    other = {0: {"v1": {"walked": 801, "fell": 50}}}
    beside = [{"go1": ["usage", "2.4323", "made-up", "--again", 3]}, {"go1": ["start", 3], "script": {"counts": other}}]
    got, steps = meanwhile.go1(w, {"at": "move:2", "do": beside}, "start", 3)      # its rollout file is in place, its record not yet
    assert got.code == 0, repr(got)
    for step in steps:
        turned_away(step)
    result = w.js("record/start-3.json")
    assert result["start_id"] == "start-3-try-1"
    text = made_up.ungz(w.get("record/start-3-rollouts.csv.gz"))
    assert made_up.sha(text) == result["rollouts_sha256"] and text == made_up.rollouts_text(made_up.start_3_lines(made_up.start_3_counts()))


@pytest.mark.parametrize("args, step, folder, files", [
    (("start", 3), "setup", "start-3-try-1", ["start-3-rollouts.csv.gz", "start-3.json"]),
    (("start", 1, "--record", "mine"), "end", "mine-start-1-try-1", ["start-1.json"]),
])
def test_a_result_is_made_ready_in_a_folder_of_its_own_try(at, args, step, folder, files):
    w = at(step)
    got, steps = meanwhile.go1(w, {"at": "move:1", "do": [{"list": ".tmp"}]}, *args)
    assert got.code == 0, repr(got)
    assert steps[0]["files"] == [f".tmp/{folder}/{name}" for name in files]
    assert not (w.folder / ".tmp" / folder).exists()


# ---- a file changed under a running command

def told(w) -> dict:
    return meanwhile.noted(w, "told.jsonl")[-1]


def test_a_policy_changed_under_start_3_is_not_what_the_container_and_the_ledger_are_told(at, part):
    w = at("setup")
    sealed = w.js("conditions.json")
    listed = part("records").listed_sha256(w.folder, ["policies/v0.f32", "policies/v1.f32"])
    change = {"at": "read_volume", "do": [{"copy": ["policies/v0.f32", "policies/v1.f32"]}]}      # once the seal was checked
    got, _ = meanwhile.go1(w, change, "start", 3, container="own")
    said = told(w)
    assert {run: said["policies"][run]["sha256"] for run in ("v0", "v1")} == {run: sealed["policies"][run]["sha256"] for run in ("v0", "v1")}
    assert (said["code_sha256"], said["lock_sha256"], said["robot_model_sha256"]) == (
        sealed["code"]["sha256"], sealed["lock"]["sha256"], sealed["robot_model"]["sha256"])
    assert w.ledger()[-1]["policies_sha256"] == listed
    assert got.code == 3 and "Stopped in the container: policy v1 differs." in got.out, repr(got)
    assert w.get("record/start-3.json") is None and w.get("record/start-3-rollouts.csv.gz") is None


def test_a_policy_changed_under_start_1_is_not_what_the_container_and_the_ledger_are_told(at, part):
    w = at("image")
    recorded = w.js("policies/policies.json")
    listed = part("records").listed_sha256(w.folder, ["policies/v0.f32", "policies/v1.f32"])
    change = {"at": "read_volume", "do": [{"copy": ["policies/v0.f32", "policies/v1.f32"]}]}
    got, _ = meanwhile.go1(w, change, "start", 1, container="own")
    said = told(w)
    assert {run: said["policies"][run]["sha256"] for run in ("v0", "v1")} == {run: recorded[run]["sha256"] for run in ("v0", "v1")}
    assert w.ledger()[-1]["policies_sha256"] == listed
    assert got.code == 3 and "Stopped in the container: policy v1 differs." in got.out, repr(got)
    assert w.get("record/start-1.json") is None


@pytest.mark.parametrize("change", [lambda data: data[:4] + struct.pack("<f", float("nan")) + data[8:], lambda data: data[:-4], lambda data: data + bytes(4)])
def test_the_bytes_of_a_policy_that_a_start_hashes_are_first_held_to_be_a_policy(at, change):
    w = at("image")
    w.put("policies/v1.f32", change(w.get("policies/v1.f32")))
    w.refuses("policies/v1.f32 is not a policy file: expected 770,016 bytes of plain numbers.", "start", 1)


def test_a_start_with_nothing_changed_tells_the_container_what_is_sealed(at):
    w = at("setup")
    sealed = w.js("conditions.json")
    got, _ = meanwhile.go1(w, {}, "start", 3)
    said = told(w)
    assert got.code == 0, repr(got)
    assert said["policies"] == {run: {"file": f"policies/{run}.f32", "sha256": sealed["policies"][run]["sha256"]} for run in ("v0", "v1")}
    assert (said["code_commit"], said["code_sha256"], said["conditions_sha256"]) == (
        sealed["code"]["commit"], sealed["code"]["sha256"], made_up.sha(w.get("conditions.json")))
