"""What the reader holds to the seal before it reads, the rules that stop a gain by themselves, and the setup check's three parts."""
from __future__ import annotations

import shutil

import pytest

import made_up
import world as world_
from test_verdict import GAIN, UP, agrees, by_hand, plain_lines, verdict

SEALED = ["conditions.json", "record/start-1.json", "record/checks.json", "policies/policies.json", "record/look.json", "record/falls.json"]


def refused(w, words: str, *args, **script):
    """The verdict is refused in one line, exit 1, and writes nothing."""
    before = w.kept()
    got = w.go1("verdict", *args, **script)
    assert (got.code, plain_lines(got.out)) == (1, [f"Refused: {words}"]), repr(got)
    assert w.kept() == before
    return got


# ---- before it reads

def test_there_is_no_verdict_before_start_3(at):
    w = at("results")
    w.remove("record/start-3.json")                                        # everything is there but start 3's result
    refused(w, "there are no results yet.")
    refused(w, "there are no results yet.", "--write")
    w.remove("record/start-3-rollouts.csv.gz")
    refused(w, "there are no results yet.")
    refused(at("code"), "there are no results yet.")


@pytest.mark.parametrize("rel", SEALED)
def test_a_sealed_file_changed_by_a_byte_stops_the_verdict_and_the_write(at, rel):
    w = at("results")
    data = w.get(rel)
    w.put(rel, data.replace(b"\n", b" \n", 1))
    refused(w, f"{rel} differs from what was sealed.")
    refused(w, f"{rel} differs from what was sealed.", "--write")
    assert w.get("record/verdict.json") is None
    w = at("stored")
    w.put(rel, data + b"\n")
    refused(w, f"{rel} differs from what was sealed.")


@pytest.mark.parametrize("rel", ["src/go1_two_policies/reading.py", "src/go1_two_policies/rule.py", "src/go1_two_policies/simulator/runner.py", "pyproject.toml"])
def test_code_changed_by_a_byte_after_the_seal_stops_the_verdict_and_the_write(at, rel):
    w = at("results")
    w.put(rel, w.get(rel) + b"\n")
    refused(w, "the code here is not the code that was sealed.")
    refused(w, "the code here is not the code that was sealed.", "--write")
    assert w.get("record/verdict.json") is None
    w = at("stored")
    w.put("src/go1_two_policies/one_more.py", "x = 1\n")                   # a file added counts too
    refused(w, "the code here is not the code that was sealed.")


@pytest.mark.parametrize("how", ["a byte changed", "a file missing", "a file more"])
def test_an_installed_copy_that_is_not_this_folders_code_is_told_to_install_again(at, tmp_path, how):
    w = at("stored")
    site = tmp_path / "site"
    shutil.copytree(w.folder / "src", site, ignore=shutil.ignore_patterns("__pycache__"))
    w.more_env["PYTHONPATH"] = f"{site}:{world_.TESTS}"
    assert w.go1("verdict").code == 0                                       # a plain install of this folder's code reads
    if how == "a byte changed":
        with open(site / "go1_two_policies" / "rule.py", "a") as f:
            f.write("\n")
    elif how == "a file missing":
        (site / "go1_two_policies" / "look.py").unlink()
    else:
        (site / "go1_two_policies" / "one_more.py").write_text("x = 1\n")
    refused(w, "the installed go1 is not this folder's code. Run: pip install .")
    refused(w, "the installed go1 is not this folder's code. Run: pip install .", "--write")


def test_a_rollout_file_that_is_not_the_recorded_one_is_refused(at):
    w = at("results")
    lines = made_up.start_3_lines(made_up.start_3_counts({0: {"v1": UP}}))
    w.put("record/start-3-rollouts.csv.gz", made_up.gz(made_up.rollouts_text(lines)))      # other rollouts under the recorded hash
    got = w.go1("verdict")
    assert got.code == 1 and len(plain_lines(got.out)) == 1 and got.said.startswith("Refused: "), repr(got)
    w = at("results")
    by_hand(w, {})
    record = w.js("record/start-3.json")
    lines = made_up.start_3_lines(made_up.start_3_counts({}))
    cells = lines[49_000 + 5_007].split(",")
    cells[4] = "0123456789abcdef"                                           # one twin's start differs
    text = made_up.rollouts_text(lines[:54_007] + [",".join(cells)] + lines[54_008:])
    w.put("record/start-3-rollouts.csv.gz", made_up.gz(text))
    w.put("record/start-3.json", made_up.text({**record, "rollouts_sha256": made_up.sha(text)}))
    got = w.go1("verdict")
    assert got.code == 1 and got.said.startswith("Refused: ") and got.said.endswith(", at run v1, condition 5, repeat 7."), repr(got)


@pytest.mark.parametrize("name", ["../x", "a/b", "a b", "."])
def test_a_folder_name_that_is_not_letters_digits_and_hyphens_is_a_wrong_command_line(at, name):
    w = at("stored")
    before = w.kept()
    assert w.go1("verdict", "--record", name).code == 2
    assert w.go1("start", 1, "--record", name).code == 2
    assert w.costly() == [] and w.kept() == before


# ---- a check with no stored pass, and a setup check that failed twice

def sealed_again(at, change):
    """A whole made-up run in which a small record was different when the list was sealed, up to start 3's result."""
    return at("code").results_by_hand(change=change)


def checks_changed(**how):
    def change(w):
        code = made_up.code_sha256(w.folder)
        w.put("record/checks.json", made_up.text(made_up.checks_file(code, **how)))
    return change


def start_1_changed(**how):
    def change(w):
        record = w.js("record/start-1.json")
        result = made_up.start_1_result(walked=197, **{k: v for k, v in how.items() if k != "missing"})
        result["checks"] = [c for c in result["checks"] if c["name"] not in how.get("missing", ())]
        w.put("record/start-1.json", made_up.text({**record, "result": result}))
    return change


RULE_5 = [("a check that did not pass", checks_changed(failed=["seeds"])), ("a plant that passed", checks_changed(plant_passed=["the cap"])),
          ("a check's name missing", checks_changed(missing=["breakdowns"])), ("a check of start 1 that did not pass", start_1_changed(failed=["push"])),
          ("a plant of start 1 that passed", start_1_changed(plant_passed=["floor"])), ("a name of start 1 missing", start_1_changed(missing=["rule"]))]


@pytest.mark.plant("fails less")
@pytest.mark.parametrize("name, change", RULE_5, ids=[r[0] for r in RULE_5])
def test_a_check_with_no_stored_pass_stops_the_gain_by_itself(at, name, change):
    w = sealed_again(at, change)
    whole = by_hand(w, GAIN)
    got, docs = verdict(w)
    f = agrees(w, got, docs, whole, checks_ok=False)
    assert f["reasons"] == [5] and plain_lines(got.out)[-3:-1] == ["Called a gain: no.", made_up.WHEN_NOT_A_GAIN[4]]


@pytest.mark.plant("breakdowns")
def test_breakdowns_and_a_check_with_no_stored_pass_are_both_named(at):
    w = sealed_again(at, checks_changed(failed=["seeds"]))
    whole = by_hand(w, {**GAIN, 3: {"v1": {**UP, "broke": 11}}})
    got, docs = verdict(w)
    f = agrees(w, got, docs, whole, checks_ok=False)
    assert f["reasons"] == [4, 5] and "Read it with" not in got.out
    assert plain_lines(got.out)[-4:-1] == ["Called a gain: no.", made_up.WHEN_NOT_A_GAIN[3], made_up.WHEN_NOT_A_GAIN[4]]


@pytest.mark.plant("fails less")
def test_a_setup_check_that_failed_twice_stops_the_gain_by_itself(at):
    w = at("results")
    whole = by_hand(w, GAIN)
    first = w.js("record/start-2.json")
    failed = {**first, "result": {**first["result"], "passed": False, "part_1": {**first["result"]["part_1"], "passed": False}}}
    w.put("record/start-2.json", made_up.text(failed))
    got, docs = verdict(w)
    assert agrees(w, got, docs, whole)["reasons"] == []                     # failed once, with no repeat in the folder: rule 6 does not hold
    w.put("record/start-2-repeat.json", made_up.text({**failed, "start_id": "start-2-try-2", "result": {**failed["result"], "attempt": "repeat"}}))
    got, docs = verdict(w)
    f = agrees(w, got, docs, whole, setup_twice=True)
    assert f["reasons"] == [6] and plain_lines(got.out)[-3:-1] == ["Called a gain: no.", made_up.WHEN_NOT_A_GAIN[5]]
    w.put("record/start-2-repeat.json", made_up.text({**first, "start_id": "start-2-try-2"}))      # the repeat passed
    got, docs = verdict(w)
    assert agrees(w, got, docs, whole)["reasons"] == []


@pytest.mark.check("fails less")
def test_the_six_sentences_are_the_sealed_ones(at, part):
    w = at("results")
    assert w.js("conditions.json")["when_not_a_gain"] == made_up.WHEN_NOT_A_GAIN
    assert len(made_up.WHEN_NOT_A_GAIN) == 6


# ---- the setup check

def setup(part, changes: dict | None = None, attempt: str = "first", keep=None) -> dict:
    lines = made_up.start_2_lines(made_up.start_2_counts(changes), attempt)
    if keep:
        lines = [line for line in lines if keep(line.split(","))]
    return part("setup_check").result(made_up.rollouts_text(lines), attempt)


PUBLISHED = [(a, b) for _, _, a, b in made_up.SETUP]


@pytest.mark.check("identical policies")
def test_a_right_setup_check_passes_all_three_parts(part):
    for attempt in ("first", "repeat"):
        got = setup(part, attempt=attempt)
        assert got["attempt"] == attempt and got["passed"] is True and set(got) == {"attempt", "part_1", "part_2", "part_3", "breakdowns", "passed"}
        assert got["part_1"] == {"v0_falls": sum(a for a, _ in PUBLISHED), "v1_falls": sum(b for _, b in PUBLISHED), "passed": True}
        assert got["part_3"] == {"word": "no significant change", "passed": True} and got["breakdowns"] == 0
        assert len(got["part_2"]["conditions"]) == 12 and got["part_2"]["passed"] is True
        for (f, p, a, b), c in zip(made_up.SETUP, got["part_2"]["conditions"]):
            assert c == {"friction": f, "push_percent": p, "v0_now": a, "v0_of": 32, "v0_p": 1.0, "v1_now": b, "v1_of": 32, "v1_p": 1.0}


def moved(run: str, by: int) -> dict:
    """Every setup condition's falls moved by `by` for one policy, as far as its 32 rollouts allow."""
    out = {}
    for s, (a, b) in enumerate(PUBLISHED):
        falls = min(32, max(0, (a if run == "v0" else b) + by))
        out[s] = {run: {"walked": 32 - falls, "fell": falls}}
    return out


@pytest.mark.plant("identical policies")
@pytest.mark.parametrize("run, by", [("v0", -5), ("v0", 5), ("v1", -9), ("v1", 5)])
def test_totals_outside_their_band_fail_part_1_alone(part, run, by):
    got = setup(part, moved(run, by))
    total = got["part_1"][f"{run}_falls"]
    low, high = (226, 302) if run == "v0" else (44, 112)
    assert not low <= total <= high, total
    assert (got["part_1"]["passed"], got["part_2"]["passed"], got["part_3"]["passed"], got["passed"]) == (False, True, True, False)


@pytest.mark.check("identical policies")
def test_totals_at_the_ends_of_their_bands_pass_part_1(part):
    for run, low, high in (("v0", 226, 302), ("v1", 44, 112)):
        for want in (low, high):
            changes, total = {}, sum(a if run == "v0" else b for a, b in PUBLISHED)
            for s, (a, b) in enumerate(PUBLISHED):                         # move one fall at a time until the total is the band's end
                falls = a if run == "v0" else b
                while total != want and 0 < falls < 32 and abs(falls - (a if run == "v0" else b)) < 6:
                    falls += 1 if want > total else -1
                    total += 1 if want > total else -1
                changes[s] = {run: {"walked": 32 - falls, "fell": falls}}
            got = setup(part, changes)
            assert got["part_1"][f"{run}_falls"] == want and got["part_1"]["passed"] is True, (run, want, total)


@pytest.mark.plant("identical policies")
def test_one_condition_far_from_its_published_count_fails_part_2_alone(part):
    s = max(range(12), key=lambda i: PUBLISHED[i][0])
    falls = PUBLISHED[s][0] - 24
    got = setup(part, {s: {"v0": {"walked": 32 - falls, "fell": falls}}})
    assert (got["part_1"]["passed"], got["part_2"]["passed"], got["part_3"]["passed"], got["passed"]) == (True, False, True, False)
    assert got["part_2"]["conditions"][s]["v0_now"] == falls and got["part_2"]["conditions"][s]["v0_p"] < 0.01 / 24


@pytest.mark.plant("identical policies")
def test_a_condition_just_inside_part_2s_level_passes_and_just_outside_fails(part):
    from poisson_prove import stats

    s = min(range(12), key=lambda i: abs(PUBLISHED[i][0] - 16))             # a condition near the middle, so there is room both ways
    published = PUBLISHED[s][0]
    p = {now: stats.fisher_test(now, 32, published, 32)[1] for now in range(33)}
    inside = min(now for now in range(published + 1) if p[now] >= 0.01 / 24)
    outside = inside - 1
    assert outside >= 0 and p[outside] < 0.01 / 24 <= p[inside]
    for now, passes in ((inside, True), (outside, False)):
        got = setup(part, {s: {"v0": {"walked": 32 - now, "fell": now}}})
        c = got["part_2"]["conditions"][s]
        assert (c["v0_now"], c["v0_p"], got["part_2"]["passed"]) == (now, round(float(p[now]), 6), passes)


@pytest.mark.plant("identical policies")
def test_a_condition_with_breakdowns_is_judged_on_the_rollouts_that_did_not_break_down(part):
    s = 0
    a = PUBLISHED[s][0]
    got = setup(part, {s: {"v0": {"walked": 0, "fell": min(a, 29), "broke": 3}}})
    c = got["part_2"]["conditions"][s]
    assert (c["v0_now"], c["v0_of"], got["breakdowns"]) == (min(a, 29), 29, 3)


@pytest.mark.plant("identical policies")
def test_one_condition_moved_20_points_between_the_twin_runs_fails_part_3_alone(part):
    got = setup(part, {4: {"v0-b": {"walked": 400, "fell": 450}}})
    assert (got["part_1"]["passed"], got["part_2"]["passed"], got["part_3"]["passed"], got["passed"]) == (True, True, False, False)
    assert got["part_3"]["word"] not in (None, "no significant change")


@pytest.mark.check("identical policies")
@pytest.mark.plant("identical policies")
def test_the_twin_runs_are_read_at_1_in_100_and_not_at_1_in_20(part):
    got = setup(part, {4: {"v0-b": {"walked": 590}}})                       # ten walks apart: a difference at 1 in 20, none at 1 in 100
    assert got["part_3"] == {"word": "no significant change", "passed": True} and got["passed"] is True
    got = setup(part, {4: {"v0-b": {"walked": 588}}})                       # twelve apart
    assert got["part_3"]["passed"] is False and got["part_3"]["word"] != "no significant change" and got["part_1"]["passed"] and got["part_2"]["passed"]


@pytest.mark.plant("identical policies")
def test_a_twin_set_cut_to_50_seeds_is_too_small_to_tell_and_fails(part):
    got = setup(part, keep=lambda c: c[0] in ("v0", "v1") or int(c[2]) < 50)
    assert got["part_3"] == {"word": "too small to tell", "passed": False} and got["passed"] is False


@pytest.mark.plant("identical policies")
def test_twin_runs_in_which_nobody_walked_have_no_word_and_fail(part):
    nobody = {s: {"v0-a": {"walked": 0, "fell": 250}, "v0-b": {"walked": 0, "fell": 250}} for s in range(12)}
    got = setup(part, nobody)
    assert got["part_3"] == {"word": None, "passed": False} and got["passed"] is False
    assert got["part_1"]["passed"] is True and got["part_2"]["passed"] is True
