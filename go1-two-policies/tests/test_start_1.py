"""Start 1: its six checks read from recorded arrays, what it may say, and the container's own stops.

The container runs here on a made-up machine (machine.py), a robot in plain numpy that does as it is told.
A fault is put into what that machine records, and the check that should see it is seen to fail.
"""
from __future__ import annotations

import json
import re

import pytest

import made_up

NAMES = made_up.START_1_CHECKS
SPEED = re.compile(r"At this speed start 2 needs about [\d,]+ s of its 800, and start 3 about [\d,]+ s of its 1,700\.")


def block(result: dict) -> list[str]:
    """What start 1 prints of its result, as the table and the two lines that stand for it."""
    out = ["check                  passes   its plant fails"]
    for c in result["checks"]:
        out.append(f"{c['name']:23s}{'yes' if c['passed'] else 'no':9s}{'yes' if c['plant_failed'] else 'no'}")
    out.append(f"The first policy walked in {result['rule_walked']} of 200 (at least 180 needed).")
    return out


def start_1(at, **machine):
    """One start 1 in a throwaway repository, with the container on the made-up machine. Returns the world and what was printed."""
    w = at("image")
    got = w.go1("start", 1, container="own", machine=machine)
    return w, got


def holds(w, got, want: dict):
    """The result in the file and the printed block are exactly these, and the exit code follows."""
    assert got.code == (0 if want["passed"] else 4), repr(got)
    record = w.js("record/start-1.json")
    assert record["result"] == want
    lines = got.lines[2:]
    assert lines[:8] == block(want), repr(got)
    assert SPEED.fullmatch(lines[8]), lines[8]
    assert lines[9:] == ["Start 1 passed." if want["passed"] else "Start 1 did not pass.", "The ledger stands at $1.1810 of $5.0000."]
    return record


def places(part, group: int, run: str | None = None, **asked) -> list[int]:
    """The places, in their group, of start 1's rows that ask for these values."""
    return [r["place"] for r in part("rows").start_1_rows()
            if r["group"] == group and (run is None or r["run"] == run) and all(r["asked"][k] == v for k, v in asked.items())]


def log_of(w) -> list[str]:
    return (w.cloud / "log.txt").read_text().splitlines()


RIGHT = made_up.start_1_result(walked=200)


# ---- a right run

@pytest.mark.check("the cap")
def test_a_right_start_1_passes_and_keeps_only_its_record(at):
    w, got = start_1(at)
    record = holds(w, got, RIGHT)
    f = lambda rel: made_up.sha(w.get(rel))
    fixed = made_up.start_record(1, "start-1-try-1", hashes={"code": made_up.code_sha256(w.folder), "settled": f("src/go1_two_policies/settled.py"),
                                 "v0": f("policies/v0.f32"), "v1": f("policies/v1.f32"), "lock": f("requirements-gpu.lock"),
                                 "robot_model": f("robot-model.json")}, started_at="", ended_at="", code_commit=w.code_commit())
    timed = ("started_at", "ended_at", "seconds")
    assert {k: v for k, v in record.items() if k not in timed + ("result", "rollouts_file", "rollouts_sha256")} == {
        k: v for k, v in fixed.items() if k not in timed}
    assert (record["rollouts_file"], record["rollouts_sha256"], record["seal_commit"], record["conditions_sha256"]) == (None, None, None, None)
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", record[k]) for k in ("started_at", "ended_at"))
    seconds = record["seconds"]
    assert set(seconds) == {"load", "batches", "saves"} and len(seconds["batches"]) == 2 and len(seconds["saves"]) == 1
    assert all(round(x, 3) == x for x in [seconds["load"], *seconds["batches"], *seconds["saves"]])
    assert sorted(rel for rel in w.kept() if rel.startswith("record/start-")) == ["record/start-1.json"]


@pytest.mark.check("the cap")
def test_start_1s_one_save_holds_only_rows_that_no_policy_drives(at, part):
    w, got = start_1(at)
    assert got.code == 0
    saved = sorted(p for p in w.on_volume() if p.startswith("start-1-try-1/"))
    assert saved == [f"start-1-try-1/{name}" for name in ("batch-000.csv", "batch-000.json", "batch-000.npz", "start.json")]
    lines = (w.volume / "start-1-try-1/batch-000.csv").read_text().split("\n")
    assert lines[0] == made_up.HEADER and lines[-1] == "" and len(lines) == 1602
    held = [(str(r["group"]), str(r["applied"]["seed"])) for r in part("rows").start_1_rows() if r["group"] in (3, 4, 5, 6)]
    assert len(held) == 176 and all(not r["acts"] for r in part("rows").start_1_rows() if r["group"] in (3, 4, 5, 6))
    cells = [x.split(",") for x in lines[1:-1]]
    assert all(c[0] == "held" for c in cells)                              # no row a policy drives: no v0, no v1
    assert [(c[1], c[3]) for c in cells] == [held[i % 176] for i in range(1600)]
    entry = json.loads((w.volume / "start-1-try-1/batch-000.json").read_text())
    assert (entry["number"], entry["runs"], entry["rollouts"], entry["start_id"]) == (0, ["held"], 1600, "start-1-try-1")


# ---- start 1 says pass or fail for each check and one share, and nothing of how the policies compare

def in_a_backward_row_of_the_second_policy(part, name: str) -> dict:
    """A fault that makes this one check fail. For all but `rule` and `two policies` it sits in one backward row of v1."""
    row = {"run": "v1", "group": 0, "places": places(part, 0, "v1", motion="backward")[:1]}
    if name == "two policies":
        return {"act": "v0 for both"}
    if name == "twins start the same":
        return {"edits": [{**row, "what": "start"}]}
    if name == "asked motion":
        return {"edits": [{**row, "what": "fed", "value": "forward"}]}
    if name == "push":
        return {"edits": [{**row, "what": "force", "value": 3.0}]}
    if name == "floor":
        return {"edits": [{**row, "what": "friction", "value": 0.61}]}
    return {"edits": [{"run": "v0", "group": 2, "places": list(range(30)), "what": "fall", "step": 150}]}


def changed_lines(log: list[str], right: list[str]) -> list[str]:
    """The lines of a log that a right run does not have, with clock times and measured seconds taken out of both."""
    plain = lambda x: re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ|\d\d:\d\d:\d\d|\d+(\.\d+)? ?s\b", "<time>", x)
    there = {plain(x) for x in right}
    return [x for x in log if plain(x) not in there]


@pytest.fixture(scope="module")
def right_log(worlds, tmp_path_factory):
    """The container's log of one right start 1."""
    w = worlds.at("image", tmp_path_factory.mktemp("right-start-1"))
    got = w.go1("start", 1, container="own")
    assert got.code == 0, repr(got)
    return log_of(w)


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("name", NAMES)
def test_a_failed_check_gives_its_name_and_nothing_of_how_the_policies_compare(at, part, right_log, name):
    w, got = start_1(at, **in_a_backward_row_of_the_second_policy(part, name))
    walked = 170 if name == "rule" else 200
    want = made_up.start_1_result(failed=[name], walked=walked)
    holds(w, got, want)                                                    # the file's result and the screen: exactly these, and no more
    allowed = {str(walked), "200", "180"}
    for line in changed_lines(log_of(w), right_log):
        low = line.lower()
        assert not any(word in low for word in ("v1", "v0", "second policy", "backward", "sideways", "turning")), line
        assert set(re.findall(r"\d+(?:\.\d+)?", line.replace("Start 1 ", ""))) <= allowed, line
        assert any(n in line for n in NAMES) or "walked in" in line or "pass" in low, line
    # A right run's log passes the same search.
    for line in right_log:
        assert "second policy" not in line.lower() and "backward" not in line.lower(), line


def test_a_right_runs_screen_and_file_say_no_more_than_they_may(at):
    w, got = start_1(at)
    record = holds(w, got, RIGHT)
    assert set(record["result"]) == {"checks", "rule_walked", "rule_of", "passed"}
    assert all(set(c) == {"name", "passed", "plant_failed"} for c in record["result"]["checks"])
    shown = "\n".join(got.lines[2:10])
    for word in ("v1", "v0", "second policy", "backward", "sideways", "turning"):
        assert word not in shown
    assert set(re.findall(r"\d+(?:\.\d+)?", shown)) == {"200", "180"}      # the share's two numbers and the 180


# ---- twins start the same

@pytest.mark.plant("the cap")
def test_twins_on_one_start_whatever_their_seed_let_the_twin_plant_pass(at):
    w, got = start_1(at, one_start=True)
    holds(w, got, made_up.start_1_result(plant_passed=["twins start the same"], walked=200))


# ---- the asked motion

@pytest.mark.plant("the cap")
@pytest.mark.parametrize("motion", list(made_up.MOTIONS))
def test_a_policy_that_goes_the_wrong_way_fails_the_asked_motion_by_itself(at, part, motion):
    w, got = start_1(at, edits=[{"run": "v1", "group": 0, "places": places(part, 0, "v1", motion=motion), "what": "wrong way"}])
    holds(w, got, made_up.start_1_result(failed=["asked motion"], walked=200))


@pytest.mark.check("the cap")
def test_falls_and_late_breakdowns_that_are_no_fault_of_the_setup_do_not_fail(at, part):
    forward = places(part, 0, "v0", motion="forward")
    turning = places(part, 0, "v1", motion="turning")
    held_315 = [p for p in places(part, 3, push_direction_deg=315)][:1]
    edits = [
        {"run": "v0", "group": 0, "places": forward[:1], "what": "fall", "step": 1},           # left out: nothing to read before step 2
        {"run": "v0", "group": 0, "places": forward[1:2], "what": "fall", "step": 30},          # read up to step 29
        {"run": "v1", "group": 0, "places": turning[:15], "what": "fall", "step": 1},           # 17 of the 32 are kept
        {"run": "v0", "group": 2, "places": list(range(20)), "what": "breakdown", "step": 30},  # 20 of 200: left out, 180 kept and walking
        {"run": "v0", "group": 3, "places": places(part, 3)[:3], "what": "breakdown", "step": 40},   # three of 128, before their push
        {"run": "v0", "group": 3, "places": places(part, 3)[5:6], "what": "breakdown", "step": 180},  # long after its push
        {"run": "v0", "group": 3, "places": held_315, "what": "facing", "value": 170},          # a right push, the robot facing another way
    ]
    w, got = start_1(at, edits=edits, contacts={"batch": 0, "count": 32768})
    holds(w, got, made_up.start_1_result(walked=180))


@pytest.mark.plant("the cap")
def test_a_motion_that_keeps_15_of_its_32_rows_fails(at, part):
    w, got = start_1(at, edits=[{"run": "v1", "group": 0, "places": places(part, 0, "v1", motion="sideways")[:17], "what": "fall", "step": 1}])
    holds(w, got, made_up.start_1_result(failed=["asked motion"], walked=200))


@pytest.mark.plant("the cap")
def test_one_row_of_the_motions_that_breaks_down_fails(at, part):
    w, got = start_1(at, edits=[{"run": "v0", "group": 0, "places": places(part, 0, "v0", motion="forward")[:1], "what": "breakdown", "step": 200}])
    holds(w, got, made_up.start_1_result(failed=["asked motion"], walked=200))


@pytest.mark.plant("the cap")
def test_a_program_that_always_feeds_forward_fails(at, part):
    rows = [{"run": run, "group": 0, "places": places(part, 0, run), "what": "fed", "value": "forward"} for run in ("v0", "v1")]
    w, got = start_1(at, edits=rows)
    holds(w, got, made_up.start_1_result(failed=["asked motion"], plant_passed=[], walked=200))


# ---- the push

PUSHED = [{"run": "v0", "group": 3}, {"run": "v0", "group": 2}, {"run": "v0", "group": 1}, {"run": "v1", "group": 1}]


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("what, value", [("gap", None), ("up", None), ("another body", None), ("scale force", 1 / 9.81), ("scale force", 1.002)])
def test_a_push_that_is_not_the_one_asked_for_fails(at, part, what, value):
    edits = [{**rows, "places": list(range(200)), "what": what, "value": value} for rows in PUSHED]
    w, got = start_1(at, edits=edits)
    holds(w, got, made_up.start_1_result(failed=["push"], walked=200))


@pytest.mark.plant("the cap")
def test_one_row_with_a_push_gone_wrong_is_enough(at, part):
    w, got = start_1(at, edits=[{"run": "v0", "group": 3, "places": places(part, 3, push_percent=40)[:1], "what": "gap"}])
    holds(w, got, made_up.start_1_result(failed=["push"], walked=200))
    w, got = start_1(at, edits=[{"run": "v0", "group": 4, "places": [0], "what": "force", "value": 0.5}])
    holds(w, got, made_up.start_1_result(failed=["push"], walked=200))


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("step", [101, 102])
def test_a_push_that_breaks_the_physics_as_it_begins_fails(at, part, step):
    w, got = start_1(at, edits=[{"run": "v0", "group": 3, "places": places(part, 3, push_percent=40), "what": "breakdown", "step": step}])
    holds(w, got, made_up.start_1_result(failed=["push"], walked=200))


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("step", [101, 102])
def test_one_walking_robot_broken_down_as_its_push_begins_fails(at, step):
    w, got = start_1(at, edits=[{"run": "v0", "group": 2, "places": [7], "what": "breakdown", "step": step}])
    holds(w, got, made_up.start_1_result(failed=["push"], walked=199))


@pytest.mark.plant("the cap")
def test_21_of_the_200_broken_down_before_their_push_are_too_many(at):
    w, got = start_1(at, edits=[{"run": "v0", "group": 2, "places": list(range(21)), "what": "breakdown", "step": 30}])
    holds(w, got, made_up.start_1_result(failed=["push", "floor", "rule"], walked=179))


@pytest.mark.plant("the cap")
def test_a_slice_of_the_held_rows_that_is_all_broken_down_fails_push_and_floor(at, part):
    slice_ = places(part, 3, friction=0.06, push_percent=40)
    assert len(slice_) == 16
    w, got = start_1(at, edits=[{"run": "v0", "group": 3, "places": slice_, "what": "breakdown", "step": 5}])
    holds(w, got, made_up.start_1_result(failed=["push", "floor"], walked=200))


# ---- the floor

@pytest.mark.plant("the cap")
@pytest.mark.parametrize("what, value", [("friction", 0.6), ("friction", 1.0), ("friction high", 0.6), ("friction low", 0.6), ("no contact", None)])
def test_a_floor_that_is_not_the_one_asked_for_fails(at, part, what, value):
    low = places(part, 3, friction=0.06)
    w, got = start_1(at, edits=[{"run": "v0", "group": 3, "places": low, "what": what, "value": value}])
    holds(w, got, made_up.start_1_result(failed=["floor"], walked=200))


@pytest.mark.plant("the cap")
def test_floor_plants_that_were_never_tried_have_not_failed(at, part):
    asks_low = places(part, 6, friction=0.06)
    assert len(asks_low) == 4
    w, got = start_1(at, edits=[{"run": "v0", "group": 6, "places": asks_low, "what": "breakdown", "step": 3}])
    holds(w, got, made_up.start_1_result(plant_passed=["floor"], walked=200))        # `passed` stays true, and start 1 fails all the same


@pytest.mark.plant("the cap")
def test_push_plants_that_were_never_tried_have_not_failed(at, part):
    rows = [r for r in part("rows").start_1_rows() if r["group"] == 5 and r["applied"]["push_start_s"] == 1.0]
    assert len(rows) == 4
    w, got = start_1(at, edits=[{"run": "v0", "group": 5, "places": [r["place"] for r in rows][:3], "what": "breakdown", "step": 50}])
    holds(w, got, made_up.start_1_result(plant_passed=["push"], walked=200))


# ---- the rule

@pytest.mark.plant("the cap")
def test_179_walks_of_200_fail_the_rule_and_180_pass(at):
    w, got = start_1(at, edits=[{"run": "v0", "group": 2, "places": list(range(21)), "what": "fall", "step": 150}])
    holds(w, got, made_up.start_1_result(failed=["rule"], walked=179))
    w, got = start_1(at, edits=[{"run": "v0", "group": 2, "places": list(range(20)), "what": "fall", "step": 150}])
    holds(w, got, made_up.start_1_result(walked=180))


# ---- the two policies

@pytest.mark.plant("the cap")
@pytest.mark.parametrize("fault", [{"act": "no tanh"}, {"act": "other 12"}, {"act": "v0 for both"}, {"one_policy": True}])
def test_a_program_that_does_not_run_the_two_recorded_policies_fails(at, fault):
    w, got = start_1(at, **fault)
    holds(w, got, made_up.start_1_result(failed=["two policies"], walked=200))


@pytest.mark.check("the cap")
def test_a_policy_with_a_spread_near_nothing_still_passes(at):
    import numpy as np

    w = at("image")
    arrays = made_up.policy_arrays(0)
    arrays[1][5] = np.float32(0.00001)
    w.put("policies/v0.f32", b"".join(a.astype("<f4").tobytes() for a in arrays))
    w.put("policies/policies.json", made_up.text(made_up.policies_list(w.folder)))
    w.commit("a policy with one spread near nothing")
    got = w.go1("start", 1, container="own")
    assert got.code == 0 and w.js("record/start-1.json")["result"]["checks"][0] == {"name": "two policies", "passed": True, "plant_failed": True}, repr(got)


# ---- the container's own stops

ENDS = f" Nothing of this start is kept. Its $1.0910 stays set aside. {made_up.SECOND_TRY}: " \
       'go1 usage <dollars> "<what happened, and what changed>" --again 1'


def stops(at, words: str, script: dict | None = None, **machine):
    w = at("image")
    got = w.go1("start", 1, container="own", machine=machine, **(script or {}))
    assert got.code == 3, repr(got)
    assert " ".join(" ".join(got.lines[2:]).split()) == words + ENDS, repr(got)
    assert w.get("record/start-1.json") is None
    return w


@pytest.mark.plant("the cap")
def test_a_contact_list_that_ran_over_ends_the_start(at):
    w = stops(at, "Stopped in the container: too many contacts in batch 1.", contacts={"batch": 1, "count": 32769})
    assert "start-1-try-1/start.json" not in w.on_volume()


@pytest.mark.plant("the cap")
def test_a_second_compile_ends_the_start(at):
    stops(at, "Stopped in the container: run_batch was compiled twice.", compiles=2)


@pytest.mark.plant("the cap")
def test_a_container_that_finds_its_own_marker_does_no_work(at):
    w = stops(at, "Modal restarted this start, and the new container stopped itself.", marker="there")
    assert w.on_volume() == ["markers/start-1-try-1.json"]


@pytest.mark.plant("the cap")
def test_a_container_that_cannot_save_its_marker_does_no_work(at):
    w = stops(at, "The start failed in the container: RuntimeError: the volume's commit did not go through", script={"end": "marker"})
    assert [p for p in w.on_volume() if not p.startswith("markers/")] == []


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("what, machine", [
    ("the code", {"given": {"src/go1_two_policies/cli.py": "\n# a made-up line\n"}}),
    ("package jax", {"packages": {"jax": "0.9.1"}}),
    ("the robot model", {"model": {"unitree_go1/go1.xml": "<mujoco model='another'/>\n"}}),
    ("policy v0", {"given": {"policies/v0.f32": "\0\0\0\0"}}),
    ("policy v1", {"given": {"policies/v1.f32": "\0\0\0\0"}})])
def test_the_container_checks_what_it_was_given_before_a_policy_is_loaded(at, what, machine):
    w = stops(at, f"Stopped in the container: {what} differs.", **machine)
    assert w.on_volume() == ["markers/start-1-try-1.json"]                 # no batch ran


# ---- start 1 holds none of the 49

def row(place: int, asked: tuple, applied: tuple | None = None) -> dict:
    """A made-up row of start 1 in a group of its own. `asked` and `applied` are friction, percent, direction and motion."""
    def side(v):
        friction, percent, direction, motion = v
        return {"friction": friction, "push_percent": percent, "push_direction_deg": direction, "motion": motion, "seed": 7_009_000 + place}
    return {"group": 9, "place": place, "run": "v0", "acts": False, "plant": applied is not None, "asked": side(asked),
            "applied": {**side(applied or asked), "push_start_s": 2.0, "cut_step": 10000}}


CONDITION_21 = row(0, (0.06, 0, 0, "forward"))                             # condition 21, written as a push of 0 at direction 0
CONDITION_27 = row(1, (0.6, 20, 90, "forward"), (0.08, 30, 270, "forward"))  # condition 27, as a plant's applied values


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("planted, number", [(CONDITION_21, 21), (CONDITION_27, 27)])
def test_start_1_is_refused_when_a_row_asks_for_or_applies_one_of_the_49(at, planted, number):
    w = at("image")
    w.refuses(f"start 1 holds condition {number}, which is one of the new ones.", "start", 1, rows=[planted])


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("planted, number", [(CONDITION_21, 21), (CONDITION_27, 27)])
def test_the_container_finds_one_of_the_49_by_itself(at, planted, number):
    w = stops(at, f"Stopped in the container: start 1 holds condition {number}, which is one of the new ones.", rows=[planted])
    assert w.on_volume() == ["markers/start-1-try-1.json"]


@pytest.mark.check("sealed file")
def test_none_of_start_1s_own_rows_asks_for_or_applies_one_of_the_49(part):
    def key(v):
        return (v["friction"], v["push_percent"], v["push_direction_deg"] if v["push_percent"] else None, v["motion"])
    new = {key(c | {"push_direction_deg": c["push_direction_deg"]}) for c in made_up.CONDITIONS}
    rows = part("rows").start_1_rows()
    assert len(rows) == 728
    for r in rows:
        assert key(r["asked"]) not in new and key(r["applied"]) not in new, r
    assert key(CONDITION_21["asked"]) in new and key(CONDITION_27["applied"]) in new
