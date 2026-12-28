"""The verdict: what it prints and stores for made-up records of every kind of result, and what it refuses to read."""
from __future__ import annotations

import json
import re

import pytest

import made_up
import words

UP = {"walked": 801, "fell": 50}
GAIN = {**{n: {"v1": UP} for n in range(14)}, 20: {"v0": {"walked": 1000, "fell": 0}, "v1": {"walked": 1000, "fell": 0}},
        **{n: {"v0": {"walked": 0, "fell": 700}, "v1": {"walked": 0, "fell": 700}} for n in (22, 23)}}
STORE = re.compile(r"The store is at (\S+)\.( Read it with: poisson-prove diff held-out-v0 held-out-v1 --event walked --store (\S+))?")


def by_hand(w, counts: dict) -> dict:
    """Start 3's two files written as the launcher writes them, for made-up counts. Returns the counts of every condition."""
    whole = made_up.start_3_counts(counts)
    lines = made_up.start_3_lines(whole)
    text = made_up.rollouts_text(lines)
    record = w.js("record/start-3.json")
    files = made_up.batch_files(3, lines, record["start_id"], record["conditions_sha256"])
    record.update(batches=made_up.batch_entries(files, record["start_id"]), rollouts_sha256=made_up.sha(text))
    w.put("record/start-3-rollouts.csv.gz", made_up.gz(text))
    w.put("record/start-3.json", made_up.text(record))
    return whole


def verdict(w, *args, **script):
    (w.cloud / "readings.jsonl").unlink(missing_ok=True)
    got = w.go1("verdict", *args, **script)
    kept = w.cloud / "readings.jsonl"
    return got, words.documents(kept.read_text().splitlines() if kept.exists() else [])


def plain_lines(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def agrees(w, got, docs, whole: dict, **how) -> dict:
    """What was printed is, line for line, what the made-up counts and Prove's answers give. Returns the facts."""
    f = words.facts(whole, docs)
    record = w.js("record/start-3.json")
    lines, why, code = words.printed(f, sha8=record["rollouts_sha256"][:8], commit7=record["seal_commit"][:7], **how)
    said = plain_lines(got.out)
    assert said[:-1] == lines, "\n".join(["printed:"] + said[:-1] + ["expected:"] + lines)
    last = STORE.fullmatch(said[-1])
    assert last, said[-1]
    assert bool(last.group(2)) == words.reads_on(f) and (last.group(3) in (None, last.group(1)))
    assert got.code == code, repr(got)
    low = got.out.replace("Held out from training means", "").lower()
    for word in words.BANNED:
        assert word not in (low.replace("relationship", "") if word == "ship" else low), word
    f["reasons"] = why
    return f


def result(at, counts: dict, *args, **how):
    w = at("results")
    whole = by_hand(w, counts)
    got, docs = verdict(w, *args)
    return w, agrees(w, got, docs, whole, **how), got


# ---- a gain, and each way of not being one

@pytest.mark.check("fails less")
@pytest.mark.check("counted conditions")
def test_a_gain_is_called_a_gain_and_every_line_is_true_of_the_records(at):
    w, f, got = result(at, GAIN)
    assert [f[k]["word"] for k in ("held_out", "plain", "falls_only")] == ["safer", "no significant change", "safer"]
    assert f["reasons"] == [] and "Called a gain: yes." in got.out
    assert sum(r["way"] == "higher" for r in f["held_out"]["rows"]) == 14 and sum(r["way"] == "lower" for r in f["falls_only"]["rows"]) == 14
    assert (f["always_failing"], f["never_failing"]) == ([22, 23], [20])
    assert "both policies failed every time on 2, and both walked every time on 1." in got.out
    assert "Same as the stored verdict" not in got.out                      # there is none yet
    assert w.get("record/verdict.json") is None


@pytest.mark.plant("fails less")
@pytest.mark.plant("identical policies")
def test_one_policy_entered_twice_is_not_a_gain(at):
    w, f, got = result(at, {})
    assert [f[k]["word"] for k in ("held_out", "plain", "falls_only")] == ["no significant change"] * 3
    assert f["reasons"] == [1] and got.out.count(made_up.WHEN_NOT_A_GAIN[0]) == 1


@pytest.mark.plant("fails less")
def test_a_gain_swapped_round_reads_worse(at):
    w, f, got = result(at, {**GAIN, **{n: {"v0": UP} for n in range(14)}})
    assert [f[k]["word"] for k in ("held_out", "plain", "falls_only")] == ["worse", "no significant change", "worse"]
    assert f["reasons"] == [1, 3]
    assert " Less often on: 00 floor 0.6, push 80% at 0; 01 floor 0.6, push 80% at 45; " in got.out
    assert " More often on: 00 floor 0.6, push 80% at 0; " in got.out


@pytest.mark.check("standing still")
@pytest.mark.plant("standing still")
def test_a_policy_that_stalls_where_the_other_fell_is_not_a_gain(at):
    w, f, got = result(at, {n: {"v1": {"fell": 0}} for n in range(37)})
    assert [f[k]["word"] for k in ("held_out", "falls_only")] == ["no significant change", "safer"]
    assert f["reasons"] == [1] and "Called a gain: no." in got.out


@pytest.mark.check("nothing worse")
@pytest.mark.plant("nothing worse")
def test_one_plain_condition_ten_points_worse_stops_the_gain(at):
    w, f, got = result(at, {**GAIN, 41: {"v1": {"walked": 870}}})
    assert f["held_out"]["word"] == "safer" and f["reasons"] == [2]
    assert "On the 12 plain conditions, 1 got significantly worse: 41 floor 0.7, no push." in got.out
    assert " What it couldn't have detected: on any one of the other 11, a drop of " in got.out


@pytest.mark.plant("nothing worse")
def test_a_plain_condition_with_nothing_to_drop_from_is_named_as_one_with_no_limit(at):
    nobody = {"v0": {"walked": 0}, "v1": {"walked": 0}}
    w, f, got = result(at, {**GAIN, 41: {"v1": {"walked": 870}}, 42: nobody})
    assert f["reasons"] == [2]
    assert ("What it couldn't have detected: on 42 floor 0.7, no push, backward, no drop could have been caught 4 times in 5. "
            "On any one of the other 10, a drop of ") in got.out
    w, f, got = result(at, {**GAIN, **{n: nobody for n in range(38, 49)}})
    assert "On 37 floor 0.45, no push, a drop of " in got.out and "Below that, a drop is caught less often." in got.out


@pytest.mark.plant("nothing worse")
def test_a_plain_set_on_which_nobody_walked_has_no_word_and_stops_the_gain(at):
    w, f, got = result(at, {**GAIN, **{n: {"v0": {"walked": 0}, "v1": {"walked": 0}} for n in range(37, 49)}})
    assert f["plain"]["word"] is None and f["reasons"] == [2]
    said = plain_lines(got.out)
    at_ = said.index("Plain conditions (12)")
    assert said[at_ + 1] == "No rollout walked under either policy, so there is nothing to compare." and said[at_ + 2].startswith("Falls only (37): ")


@pytest.mark.plant("counted conditions")
def test_a_trade_names_what_went_each_way_and_is_not_a_gain(at):
    trade = {0: {"v1": UP}, **{n: {"v1": {"walked": 801}} for n in range(1, 14)}, 15: {"v1": {"walked": 400, "fell": 350}},
             16: {"v1": {"walked": 400, "fell": 350}}, 17: {"v1": {"fell": 300}}}
    w, f, got = result(at, trade)
    assert [f[k]["word"] for k in ("held_out", "falls_only")] == ["trade", "trade"] and f["reasons"] == [1, 3]
    falls = f["falls_only"]["rows"]
    assert (sum(r["way"] == "higher" for r in falls), sum(r["way"] == "lower" for r in falls)) == (3, 1)      # on falls, 3 up and 1 down
    assert "fell significantly less often than the first on 1 of the 37 conditions, and significantly more often on 3. More often on: " in got.out
    assert got.out.count("So on these conditions the second policy walks more often somewhere and falls more often somewhere.") == 1


@pytest.mark.plant("counted conditions")
def test_nobody_walking_on_the_37_has_no_word_and_no_way_to_read_it(at):
    w, f, got = result(at, {n: {"v0": {"walked": 0}, "v1": {"walked": 0}} for n in range(37)})
    assert f["held_out"]["word"] is None and f["reasons"] == [1]
    assert "both policies failed every time on 37, and both walked every time on 0." in got.out
    assert "Read it with" not in got.out and "Held-out conditions (37):" not in got.out


@pytest.mark.plant("counted conditions")
def test_one_breakdown_keeps_a_condition_off_both_lists(at):
    w, f, got = result(at, {**GAIN, 20: {"v0": {"walked": 999, "fell": 0, "broke": 1}, "v1": {"walked": 1000, "fell": 0}}})
    assert f["never_failing"] == [] and "Rollouts in which physics broke down: 1 of 98,000." in got.out
    assert "both policies failed every time on 2, and both walked every time on 0." in got.out
    assert " 1.000 1.000 +0.000 " in " ".join(got.out.split())           # 999 of the 999 that did not break down
    w, f, got = result(at, {**GAIN, 22: {"v0": {"walked": 0, "fell": 699, "broke": 1}, "v1": {"walked": 0, "fell": 700}}})
    assert f["always_failing"] == [23] and "both policies failed every time on 1, and both walked every time on 1." in got.out


# ---- breakdowns

@pytest.mark.check("breakdowns")
def test_ten_breakdowns_in_a_thousand_and_falls_that_broke_down_later_leave_the_verdict(at):
    w, f, got = result(at, {**GAIN, 3: {"v1": {**UP, "broke": 10}}, 5: {"v0": {"fell_then_broke": 11}}})
    assert f["broke"] == [] and f["reasons"] == [] and "Rollouts in which physics broke down: 10 of 98,000." in got.out
    assert "There is no verdict" not in got.out


@pytest.mark.plant("breakdowns")
@pytest.mark.parametrize("more", [{}, {40: {"v0": {"broke": 11}}}], ids=["one condition", "two conditions"])
def test_eleven_breakdowns_in_a_thousand_stop_the_verdict(at, more):
    w, f, got = result(at, {**GAIN, 3: {"v1": {**UP, "broke": 11}}, **more})
    assert f["reasons"] == [4]
    labels = "03 floor 0.6, push 80% at 180" + ("; 40 floor 0.45, no push, turning" if more else "")
    said = plain_lines(got.out)
    assert said[3] == f"There is no verdict: physics broke down in more than 1 in 100 rollouts on {labels}."
    assert said[4].startswith(f"Rollouts in which physics broke down: {22 if more else 11} of 98,000.")
    assert said[5:7] == ["Called a gain: no.", made_up.WHEN_NOT_A_GAIN[3]] and len(said) == 8 and "Read it with" not in said[7]
    for gone in ("Held-out conditions", "Plain conditions", "Falls only", "McNemar", "caught 4 in 5"):
        assert gone not in got.out
    assert not [line for line in said if line.startswith("condition ")]


# ---- the stored verdict

@pytest.mark.check("fails less")
def test_write_stores_the_verdict_and_the_command_then_says_it_is_the_same(at):
    w = at("results")
    whole = by_hand(w, GAIN)
    got, docs = verdict(w)
    agrees(w, got, docs, whole)
    assert "Same as the stored verdict" not in got.out and got.code == 0 and w.get("record/verdict.json") is None
    got, docs = verdict(w, "--write")                                      # it prints the block as any reader gets it from then on
    f = agrees(w, got, docs, whole, stored="yes")
    assert got.code == 0
    want = words.stored(f, w.js("record/start-3.json")["rollouts_sha256"], [])
    assert w.js("record/verdict.json") == want and w.get("record/verdict.json") == made_up.text(want).encode()
    got, docs = verdict(w)
    agrees(w, got, docs, whole, stored="yes")
    assert got.code == 0


@pytest.mark.plant("fails less")
def test_a_stored_verdict_that_differs_is_told_and_exits_4(at):
    w = at("results")
    whole = by_hand(w, GAIN)
    assert verdict(w, "--write")[0].code == 0
    stored = w.js("record/verdict.json")
    stored["falls_only"]["conditions"][0]["v1_events"] -= 1               # one stored fall removed
    w.put("record/verdict.json", made_up.text(stored))
    got, docs = verdict(w)
    agrees(w, got, docs, whole, stored="no")
    assert got.code == 4
    w.put("record/verdict.json", made_up.text({**stored, "called_a_gain": False, "reasons": [1]}))
    assert verdict(w)[0].code == 4


@pytest.mark.check("breakdowns")
def test_the_stored_verdict_of_no_verdict_and_of_no_word_keeps_the_counts_and_nothing_else(at):
    w = at("results")
    whole = by_hand(w, {**GAIN, 3: {"v1": {**UP, "broke": 11}}})
    got, docs = verdict(w, "--write")
    f = agrees(w, got, docs, whole, stored="yes")
    stored = w.js("record/verdict.json")
    assert stored == words.stored(f, w.js("record/start-3.json")["rollouts_sha256"], [4])
    assert stored["held_out"]["word"] is None and stored["held_out"]["significantly_more"] is None
    assert stored["held_out"]["conditions"][3] == {"number": 3, "v0_events": 612, "v0_of": 1000, "v1_events": 801, "v1_of": 989, "counts": None,
                                                   "direction": None, "rise_limit": None, "fall_limit": None}
    w = at("results")
    whole = by_hand(w, {n: {"v0": {"walked": 0}, "v1": {"walked": 0}} for n in range(37)})
    got, docs = verdict(w, "--write")
    f = agrees(w, got, docs, whole, stored="yes")
    stored = w.js("record/verdict.json")
    assert stored == words.stored(f, w.js("record/start-3.json")["rollouts_sha256"], [1])
    assert (stored["held_out"]["word"], stored["held_out"]["significantly_more"], stored["held_out"]["significantly_less"]) == (None, 0, 0)
    assert all(c["counts"] is False and c["direction"] is None and c["rise_limit"] is None for c in stored["held_out"]["conditions"])
    assert stored["always_failing"] == list(range(37))


# ---- what Prove says, and what is read of it

def gain(at):
    w = at("results")
    return w, by_hand(w, GAIN)


@pytest.mark.plant("counted conditions")
def test_a_condition_flagged_worse_that_does_not_count_is_not_counted(at):
    w, whole = gain(at)
    got, docs = verdict(w, prove={"only": "held-out-v0:walked", "cells": {"30 ": {"verdict": "worse", "holm": True, "p_adjusted": 0.001}}})
    f = agrees(w, got, docs, whole)
    assert f["reasons"] == [] and " Less often on" not in got.out
    # A direction on a condition that does not count is no count: a total that takes it for one is not the cells' total.
    got, _ = verdict(w, prove={"only": "held-out-v0:walked", "cells": {"30 ": {"holm_one_sided_direction": "lower"}}, "event": {"n_holm_lower": 1}})
    assert got.code == 1 and got.said.startswith("Refused: Prove's answer is not the one expected: ") and len(plain_lines(got.out)) == 1, repr(got)


@pytest.mark.plant("counted conditions")
def test_proves_cells_in_another_order_stay_beside_their_own_labels(at):
    w, whole = gain(at)
    got, docs = verdict(w, prove={"reverse": True})
    plain, _ = verdict(w)
    agrees(w, got, docs, whole)
    assert plain_lines(got.out)[:-1] == plain_lines(plain.out)[:-1]


@pytest.mark.plant("counted conditions")
def test_totals_that_disagree_with_the_cells_or_a_label_that_is_missing_are_refused(at):
    w, whole = gain(at)
    for change in ({"event": {"n_holm_higher": 13}}, {"event": {"n_holm_lower": 1}}, {"drop_cell": "05 "},
                   {"cells": {"05 ": {"holm_one_sided_direction": "lower"}}}):
        got, _ = verdict(w, prove={"only": "held-out-v0:walked", **change})
        assert got.code == 1 and got.said.startswith("Refused: Prove's answer is not the one expected: ") and got.said.endswith("."), repr(got)
        assert len(plain_lines(got.out)) == 1


EXPECTED = {"schema": "poisson-prove.diff/2", "method": "bh", "verdict_rule": "holm", "q": 0.01, "threshold": 0.05, "threshold_source": "default",
            "seed_identity_match": False, "n_tests": 36}


@pytest.mark.check("fails less")
def test_proves_document_is_the_expected_one(at):
    w, whole = gain(at)
    got, docs = verdict(w)
    assert got.code == 0
    for key, n in (("held_out", 37), ("plain", 12), ("falls_only", 37)):
        doc = docs[key]
        assert (doc["schema"], doc["method"], doc["verdict_rule"], doc["q"], doc["threshold"], doc["threshold_source"], doc["seed_identity_match"],
                doc["n_tests"]) == ("poisson-prove.diff/1", "mcnemar_bh", "holm-one-sided", 0.05, 0.1, "recorded", True, n)


@pytest.mark.plant("fails less")
@pytest.mark.parametrize("key", list(EXPECTED))
def test_an_answer_of_proves_that_is_not_the_expected_one_is_refused_by_its_key(at, key):
    w, whole = gain(at)
    for only in ("held-out-v0:walked", "plain-v0:walked", "held-out-v0:fell"):
        got, _ = verdict(w, prove={"only": only, "set": {key: EXPECTED[key]}})
        assert (got.code, got.said) == (1, f"Refused: Prove's answer is not the one expected: {key}."), repr(got)


@pytest.mark.plant("fails less")
def test_a_run_written_without_the_accepted_change_is_refused(at):
    w, whole = gain(at)
    got = w.go1("verdict", manifest="no accepted change")
    assert got.code == 1 and re.fullmatch(r"Refused: Prove's answer is not the one expected: threshold(_source)?\.", got.said), repr(got)


@pytest.mark.plant("nothing worse")
@pytest.mark.parametrize("word, why", [("too small to tell", [2]), ("trade", [2]), ("safer", [])])
def test_a_word_on_the_plain_set_that_is_neither_of_the_two_stops_the_gain(at, word, why):
    w, whole = gain(at)
    got, docs = verdict(w, prove={"only": "plain-v0:walked", "set": {"verdict": word}})
    f = agrees(w, got, docs, whole)
    assert f["reasons"] == why and f"Plain conditions (12): {word}" in got.out


@pytest.mark.plant("nothing worse")
def test_a_plain_condition_that_counts_as_worse_stops_the_gain_whatever_the_word_on_the_plain_set(at):
    w, whole = gain(at)
    worse = {"cells": {"41 ": {"holm_one_sided": True, "holm_one_sided_direction": "lower"}}, "event": {"n_holm_lower": 1}}
    got, _ = verdict(w, prove={"only": "plain-v0:walked", **worse})        # the word stays `no significant change`
    said = plain_lines(got.out)
    if got.code == 1:                                                       # an answer that does not agree with itself may be refused whole
        assert got.said.startswith("Refused: Prove's answer is not the one expected: ") and len(said) == 1, repr(got)
    else:
        assert "Called a gain: no." in said and made_up.WHEN_NOT_A_GAIN[1] in said and "Called a gain: yes." not in said, repr(got)


READ = ("schema", "method", "verdict_rule", "q", "threshold", "threshold_source", "seed_identity_match", "n_tests", "verdict")
READ_OF_A_CELL = ("holm_one_sided", "holm_one_sided_direction", "mde_rise_verdict", "mde_fall_verdict")


def read_of(doc: dict, event: str) -> dict:
    """Every key of Prove's answer that the reader reads."""
    by = doc["by_event"][event]
    return {**{k: doc[k] for k in READ}, "n_holm_higher": by["n_holm_higher"], "n_holm_lower": by["n_holm_lower"],
            "cells": {c["config"]["condition"]: {k: c[k] for k in READ_OF_A_CELL} for c in by["cells"]}}


@pytest.mark.check("fails less")
@pytest.mark.plant("fails less")
def test_nothing_that_is_read_moves_with_the_number_of_permutations(at):
    import subprocess
    import sys

    w, whole = gain(at)
    got, docs = verdict(w)
    kept = [json.loads(line) for line in (w.cloud / "readings.jsonl").read_text().splitlines()]
    for entry in kept:
        assert "--permutations" in entry["args"] and entry["args"][entry["args"].index("--permutations") + 1] == "1"
    entry = next(e for e in kept if e["runs"] == ["plain-v0", "plain-v1"])
    args = [a for i, a in enumerate(entry["args"]) if a != "--permutations" and entry["args"][i - 1] != "--permutations"]
    args = args[args.index("diff"):]
    full = subprocess.run([sys.executable, "-m", "poisson_prove", *args], capture_output=True, text=True, env=w.env(), timeout=900)
    assert full.returncode == 0, full.stderr[-2000:]
    ours, theirs = read_of(json.loads(entry["out"]), "walked"), read_of(json.loads(full.stdout), "walked")
    assert ours == theirs
    changed = json.loads(full.stdout)
    changed["by_event"]["walked"]["cells"][0]["mde_fall_verdict"] = 0.5
    assert read_of(changed, "walked") != ours                               # the comparison sees one read key moved
