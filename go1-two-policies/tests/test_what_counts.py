"""What a command takes as done, as sealed and as set aside: not a file's word for itself.

The sealed list is held to everything the settled numbers give. A set-aside line is held to its start's own amount
and seconds. What is on the public main branch counts, whatever is missing in the folder. Start 1's record is held to
its batches, its times and its count before it is kept and before the seal. A folder that cannot be written is
refused before the start, and a start whose last file is in place is complete.
"""
from __future__ import annotations

import json
import os

import pytest

import made_up
import meanwhile

KEPT = "Nothing of this start is kept."
DONE_3 = "start 3 is complete. It is not run twice."
DONE_2 = "the setup check is done. It is not run again."


def rewrite(w, rel: str, change) -> None:
    value = w.js(rel)
    change(value)
    w.put(rel, made_up.text(value))


def ledger_with(w, number: int, **fields) -> None:
    """The ledger with some fields of one line changed by hand, the line still in its form."""
    lines = w.ledger()
    lines[number - 1].update(fields)
    w.put("record/ledger.jsonl", "".join(made_up.ledger_line(x) + "\n" for x in lines))


# ---- the sealed list is the settled one, whole

def other_list(w, **fields) -> None:
    """Before the seal's first commit: condition 37, a plain one, written again with other values, label and all."""
    def change(sealed):
        for c in sealed["conditions"]:
            if c["number"] == 37:
                c["label"] = c["label"].replace(f"{c['friction']:g}", f"{fields.get('friction', c['friction']):g}")
                c.update(fields)
    rewrite(w, "conditions.json", change)


def test_a_list_sealed_with_another_condition_is_refused_by_start_2(at):
    w = at("start-1")
    w.ok("seal")
    other_list(w, friction=0.6)                     # the floor that start 1 has driven with both policies
    w.commit("the sealed file")
    w.merge("run")
    w.refuses("conditions.json holds a list that is not right: conditions is not what the settled numbers give.", "start", 2)


# A launcher that takes the list as it parses, without holding it to the settled numbers.
LENIENT = ["guards", "        seal = conditions.Seal(raw, commit)\n",
           "        seal = conditions.Seal.__new__(conditions.Seal)\n"
           "        seal.raw, seal.value, seal.commit = bytes(raw), conditions.parse(raw), commit\n"]


def test_the_container_stops_on_a_public_list_that_is_not_the_settled_one(at):
    w = at("start-1")
    w.ok("seal")
    other_list(w, friction=0.6)
    w.commit("the sealed file")
    w.merge("run")
    got, _ = meanwhile.go1(w, {}, "start", 2, container="own", swap=[LENIENT])     # the launcher lets it by: the container does not
    assert got.code == 3, repr(got)
    assert "Stopped in the container: conditions.json is not a sealed list: conditions is not what the settled numbers give." in " ".join(got.out.split()), repr(got)
    assert [p for p in w.on_volume() if p.startswith("start-2-try-1/")] == []


@pytest.mark.parametrize("field, change", [
    ("seeds", lambda s: s["seeds"]["new"].update(first=s["seeds"]["new"]["first"] + 1)),
    ("rule", lambda s: s["rule"].update(most_tilt_deg=s["rule"]["most_tilt_deg"] + 1.0)),
    ("setup_check", lambda s: s["setup_check"].update(v0_band=[0, 384])),
    ("start_1", lambda s: s["start_1"]["pass_marks"].update(rule_least_walked=0)),
    ("when_not_a_gain", lambda s: s["when_not_a_gain"].reverse()),
])
def test_a_sealed_file_with_any_settled_part_changed_is_no_seal(at, part, field, change):
    w = at("sealed")
    sealed = w.js("conditions.json")
    conditions = part("conditions")
    conditions.Seal(made_up.text(sealed).encode(), "0" * 40)                 # as written, it is one
    change(sealed)
    with pytest.raises(ValueError, match=f"{field} is not what the settled numbers give"):
        conditions.Seal(made_up.text(sealed).encode(), "0" * 40)


# ---- a set-aside line holds its start's own amount and seconds

def test_a_set_aside_edited_to_nothing_does_not_make_room_under_the_cap(at):
    w = at("sealed")
    w.stop_apps()
    w.ok("usage", "2.9000", "made-up")
    w.ok("start", 2)
    w.switch("setup", new=True)
    w.commit("the setup check")
    w.merge("setup")
    w.refuses("start 3 sets aside $2.0360, and the ledger would stand at $6.1989, over the $5.0000 cap.", "start", 3)
    assert [x["kind"] for x in w.ledger()] == ["set-aside", "built", "set-aside", "usage", "set-aside"]
    ledger_with(w, 5, usd="0.0000", sum_after_usd="2.9000")                 # an amount and a sum that agree with each other
    w.refuses("the ledger is not whole: line 5.", "start", 3)


@pytest.mark.parametrize("fields", [{"limit_s": 700}, {"set_aside_s": 1469}, {"usd": "1.2628"}])
def test_a_set_aside_with_other_seconds_or_another_amount_than_its_start_has_is_refused(at, fields):
    w = at("setup")
    assert w.ledger()[3]["start_id"] == "start-2-try-1"
    if "usd" in fields:                             # a ten-thousandth less, and the sum that goes with it
        fields = {**fields, "sum_after_usd": made_up.usd(made_up.cents(w.ledger()[2]["sum_after_usd"]) + made_up.cents(fields["usd"]))}
    ledger_with(w, 4, **fields)
    w.refuses("the ledger is not whole: line 4.", "start", 3)


# ---- what is public counts, whatever is missing here

def test_start_3_is_done_once_its_result_is_public_whatever_is_missing_here(at):
    w = at("end")
    w.stop_apps()
    w.remove("record/start-3.json")
    w.refuses(DONE_3, "usage", "2.4323", "made-up", "--again", 3)
    w.refuses(DONE_3, "start", 3)


def test_the_setup_check_is_done_once_its_pass_is_public_whatever_is_missing_here(at):
    w = at("setup")
    w.stop_apps()
    w.remove("record/start-2.json")
    w.refuses(DONE_2, "usage", "1.2000", "made-up", "--again", 2)


def test_a_repeat_that_passed_does_not_count_with_the_failed_first_one_nowhere(at):
    w = at("sealed")
    assert w.go1("start", 2, passes=False).code == 4
    w.stop_apps()
    w.ok("usage", "0.9203", "the setup check failed; made-up", "--again", 2)
    w.ok("start", 2)
    for name in ("start-2.json", "start-2-rollouts.csv.gz"):
        w.remove(f"record/{name}")
    w.switch("setup", new=True)
    w.commit("the repeat alone")
    w.merge("setup")
    w.refuses("the setup check passed on its repeat, and record/start-2.json, the first one that failed, is not here. A repeat counts only "
              "with the failed first one beside it, here and on the public main branch.", "start", 3)


# ---- start 1's record, before it is kept and before the seal

def not_this_start(what: str) -> str:
    return f"start-1-try-1/start.json is not the record of this start: {what}."


def test_a_start_1_whose_count_does_not_carry_its_rule_check_is_not_kept(at):
    w = at("image")
    got = w.go1("start", 1, walked=0)               # every flag says passed, and nobody walked
    assert got.code == 3 and not_this_start("result") + " " + KEPT in " ".join(got.out.split()), repr(got)
    assert w.get("record/start-1.json") is None


@pytest.mark.parametrize("set_, what", [
    ({"seconds.batches": []}, "seconds"), ({"seconds.saves": []}, "seconds"), ({"seconds.batches": [108.0]}, "seconds"),
    ({"batches": []}, "batches"), ({"result.rule_of": 400}, "result"), ({"result.rule_walked": 201}, "result"),
])
def test_a_start_1_record_without_its_batches_its_times_or_its_200_is_not_kept(at, set_, what):
    w = at("image")
    change = {"at": "fetch:1", "do": [{"volume": "start-1-try-1/start.json", "set": set_}]}
    got, _ = meanwhile.go1(w, change, "start", 1)
    assert got.code == 3 and not_this_start(what) + " " + KEPT in " ".join(got.out.split()), repr(got)
    assert w.get("record/start-1.json") is None


@pytest.mark.parametrize("change, what", [
    (lambda v: v.update(batches=[]), "batches"),
    (lambda v: v["batches"][0].update(rollouts=1), "batches"),
    (lambda v: v["seconds"].update(saves=[]), "seconds"),
    (lambda v: v["result"].update(rule_walked=0), "result"),
    (lambda v: v["result"].update(rule_of=100, rule_walked=100), "result"),
    (lambda v: v["result"].update(rule_of=400), "result"),
])
def test_the_seal_is_not_written_on_a_start_1_record_that_is_not_whole(at, change, what):
    w = at("start-1")
    rewrite(w, "record/start-1.json", change)
    w.commit("start 1, changed by hand")
    w.refuses(f"record/start-1.json is not the record of a whole start 1: {what}.", "seal")


# ---- the arrays a batch is run with

REVERSED = ["launch", 'policies["v0" if runs[0].startswith("v0") else "v1"]', 'policies["v1" if runs[0].startswith("v0") else "v0"]']


def test_start_1_sees_a_batch_run_with_the_other_policys_arrays(at):
    w = at("image")
    got, _ = meanwhile.go1(w, {}, "start", 1, container="own", swap=[REVERSED])
    assert got.code == 4 and "Start 1 did not pass." in got.out, repr(got)
    checks = {c["name"]: c for c in w.js("record/start-1.json")["result"]["checks"]}
    assert checks["two policies"] == {"name": "two policies", "passed": False, "plant_failed": True}


def test_start_2_stops_before_a_batch_is_run_with_the_other_policys_arrays(at):
    w = at("sealed")
    got, _ = meanwhile.go1(w, {}, "start", 2, container="own", swap=[REVERSED])
    assert got.code == 3 and "Stopped in the container: batch 0 was handed arrays that are not the recorded policy v0." in got.out, repr(got)
    assert [p for p in w.on_volume() if p.startswith("start-2-try-1/")] == []


# ---- a folder that cannot be written

def test_a_folder_of_ones_own_that_is_a_file_is_refused_before_the_start(at):
    w = at("end")
    w.refuses("NOTICE is a file in this folder, so results cannot be kept in NOTICE/. Take another name, such as mine.",
              "start", 1, "--record", "NOTICE")


def test_a_folder_of_ones_own_that_cannot_be_written_is_refused_before_the_start(at):
    w = at("end")
    mine = w.folder / "mine"
    mine.mkdir()
    os.chmod(mine, 0o555)
    try:
        if os.access(mine, os.W_OK):                # whoever may write everywhere has no such folder
            return
        w.refuses("mine/ cannot be written to, so results could not be kept in it. Make it writable, or take another name.",
                  "start", 1, "--record", "mine")
    finally:
        os.chmod(mine, 0o755)


@pytest.mark.parametrize("step, args", [("records", ("image",)), ("image", ("start", 1)), ("start-1", ("seal",)),
                                        ("start-1", ("usage", "0.50", "the figure on Modal's page"))])
def test_our_own_folder_of_results_that_cannot_be_written_is_refused_before_anything_is_asked_of_modal(at, step, args):
    w = at(step)
    record, before = w.folder / "record", w.calls()
    os.chmod(record, 0o555)
    try:
        if os.access(record, os.W_OK):
            return
        w.refuses("record/ cannot be written to, so the ledger and the results could not be kept in it. Make it writable.", *args)
        assert w.calls() == before
    finally:
        os.chmod(record, 0o755)


# ---- the last file in place is the end

@pytest.mark.parametrize("n, step, moves, script, code", [
    (3, "setup", 2, {}, 0), (2, "sealed", 2, {}, 0), (1, "image", 1, {}, 0), (1, "image", 1, {"failed": ["floor"]}, 4),
])
def test_ctrl_c_after_the_last_file_is_in_place_ends_a_complete_start(at, n, step, moves, script, code):
    w = at(step)
    got, _ = meanwhile.go1(w, {"at": f"moved:{moves}", "do": [{"interrupt": True}]}, "start", n, **script)
    assert got.code == code, repr(got)
    assert got.lines[2:] == [f"Start {n} is complete: its result is in record/. Ctrl-C came after its last file was in place.",
                             f"The ledger stands at ${made_up.usd(w.sum())} of $5.0000."], repr(got)
    assert w.js(f"record/start-{n}.json")["start_id"] == f"start-{n}-try-1"
    if n == 3:
        w.refuses(DONE_3, "start", 3)


def test_ctrl_c_before_the_last_file_is_in_place_is_still_ctrl_c(at):
    w = at("setup")
    got, _ = meanwhile.go1(w, {"at": "move:2", "do": [{"interrupt": True}]}, "start", 3)
    assert got.code == 130 and len(got.lines) == 2, repr(got)
    assert w.get("record/start-3.json") is None


# ---- a network lost while the container runs

def test_a_network_lost_while_the_container_runs_is_told_as_that(at):
    w = at("setup")
    got, _ = meanwhile.go1(w, {"at": "run", "do": [{"lose": "Deadline exceeded"}]}, "start", 3)
    assert got.code == 3, repr(got)
    assert " ".join(" ".join(got.lines[2:]).split()) == (
        "The launcher lost Modal while the container ran: ConnectionError: Deadline exceeded " + KEPT + " Its $2.0360 stays set aside. "
        + made_up.SECOND_TRY + ': go1 usage <dollars> "<what happened, and what changed>" --again 3')
    assert w.get("record/start-3.json") is None
