"""The rows a start runs: one row a rollout, saying what is asked and what the simulator is given.

Each row holds what is **asked** (what a check expects) and what is **applied** (what the program
gets). In a real row the two are equal. A plant is a row where they differ, so that a check can be
seen to fail on it.

There are two ways to get rows, and no third. `start_1_rows()` takes nothing and reads no file: the
first start checks the wiring, and none of its rows is one of the 49 conditions. `sealed_rows()`
takes a seal, so the setup check and the 49 conditions can only be run from a sealed list.
"""
from __future__ import annotations

import math

import numpy as np

from . import conditions, settled


def _side(friction, percent, direction, motion, seed) -> dict:
    return {"friction": friction, "push_percent": percent, "push_direction_deg": direction if percent else None, "motion": motion, "seed": seed}


def _row(group: int, place: int, run: str, acts: bool, asked: dict, plant: dict | None = None) -> dict:
    applied = {**asked, "push_start_s": settled.PUSH_START_S, "cut_step": settled.NO_CUT_STEP, **(plant or {})}
    return {"group": group, "place": place, "run": run, "acts": acts, "plant": plant is not None, "asked": asked, "applied": applied}


def start_1_rows() -> list[dict]:
    """The 728 rows of the first start: the first policy's 560, then the second policy's 168.

    Groups 0 to 2 are driven by a policy. Groups 3 to 6 are held: no policy acts, and only the floor
    and the push are read from them. Groups 5 to 8 are plants. A row's seed is
    7,000,000 + 1,000 x group + its place in the group."""
    first = settled.SEEDS["start_1"]
    seed = lambda group, place: first["first"] + first["per_condition"] * group + place
    friction, percent, direction, forward = settled.PUBLISHED_ROW
    rows = []

    def add(group, run, acts, values, count=1, **plant):
        for _ in range(count):
            place = sum(1 for r in rows if r["group"] == group and r["run"] == run)
            rows.append(_row(group, place, run, acts, _side(*values, seed(group, place)), plant or None))

    for run in conditions.RUNS:
        for motion in settled.MOTIONS:                                          # group 0: each motion, with no push
            add(0, run, True, (friction, 0, None, motion), settled.MOTION_ROWS)
        add(1, run, True, settled.PUBLISHED_ROW, settled.PUBLISHED_ROLLOUTS)      # group 1: the published condition
        if run == "v1":
            for place in range(settled.TWIN_PLANT_ROWS):                        # group 8: asked for a twin's seed, given another
                asked = _side(*settled.PUBLISHED_ROW, seed(1, place))
                rows.append(_row(8, place, run, True, asked, {"seed": seed(8, place)}))
            continue
        add(2, run, True, settled.PUBLISHED_ROW, settled.PASS_MARKS["rule_rollouts"])    # group 2: the rule is tried on these
        for held_friction in settled.HELD_FRICTIONS:                            # group 3: held, pushed from every side
            for held_direction in settled.HELD_DIRECTIONS:
                for held_percent in settled.HELD_PERCENTS:
                    add(3, run, False, (held_friction, held_percent, held_direction, forward), settled.HELD_REPEATS)
        add(4, run, False, (friction, 0, None, forward), settled.NO_PUSH_ROWS)    # group 4: held, no push
        wrong = settled.PUSH_PLANTS
        for plant_direction in settled.PUSH_PLANT_DIRECTIONS:                   # group 5: a push that is not the one asked for
            pushed = (friction, settled.PUSH_PLANT_PERCENT, plant_direction, forward)
            add(5, run, False, pushed, push_direction_deg=wrong["direction"])
            add(5, run, False, pushed, push_percent=wrong["percent"])
            add(5, run, False, pushed, push_start_s=wrong["start_s"])
            add(5, run, False, pushed, cut_step=wrong["cut_step"])
            add(5, run, False, (friction, 0, None, forward), push_percent=settled.PUSH_PLANT_PERCENT, push_direction_deg=plant_direction)
        for asked_frictions, given in settled.FLOOR_PLANTS:                     # group 6: a floor that is not the one asked for
            for asked_friction in asked_frictions:
                add(6, run, False, (asked_friction, *settled.FLOOR_PLANT_PUSH, forward), settled.FLOOR_PLANT_ROWS, friction=given)
        for motion in list(settled.MOTIONS)[1:]:                                # group 7: asked for another motion, given forward
            add(7, run, True, (friction, 0, None, motion), settled.MOTION_PLANT_ROWS, motion=forward)
    return rows


def sealed_rows(seal, start: int, attempt: str = "first") -> list[dict]:
    """The rows of the setup check (start 2) or of the 49 conditions (start 3), from a seal and from nothing else.

    `attempt` is `repeat` for the one repeat of the setup check, which runs on seeds of its own. The order is the
    order of the rollout file: by run, then condition, then repeat. `group` is the condition's number as that file
    writes it, and `place` the repeat."""
    if not isinstance(seal, conditions.Seal):
        raise TypeError("rows are made only from a seal that passed its checks, not from a file, a path or anything else")
    if attempt not in ("first", "repeat"):
        raise ValueError(f"not an attempt: {attempt!r}")
    sealed = seal.value
    rows = []
    if start == 3:
        for run in conditions.RUNS:
            for c in sealed["conditions"]:
                for j in range(sealed["seeds"]["new"]["per_condition"]):
                    seed = conditions.seed(3, run, c["number"], j, seeds=sealed["seeds"])
                    asked = _side(c["friction"], c["push_percent"], c["push_direction_deg"], c["motion"], seed)
                    rows.append(_row(c["number"], j, run, True, asked))
    elif start == 2:
        listed = sealed["setup_check"]["conditions"]
        for run in conditions.SETUP_RUNS:
            name = ("setup_" if attempt == "first" else "repeat_") + ("published" if run in conditions.RUNS else "fresh")
            for s, c in enumerate(listed):
                for j in range(sealed["seeds"][name]["per_condition"]):
                    seed = conditions.seed(2, run, s, j, attempt, seeds=sealed["seeds"])
                    asked = _side(c["friction"], c["push_percent"], settled.PUBLISHED_PUSH_DIRECTION_DEG, "forward", seed)
                    rows.append(_row(settled.SETUP_FIRST_CONDITION + s, j, run, True, asked))
    else:
        raise ValueError(f"start {start} has no sealed rows")
    return rows


def key(side: dict) -> tuple:
    """What makes a row one of the 49: friction, push in % of weight, direction and motion. No push has no direction."""
    return (side["friction"], side["push_percent"], side["push_direction_deg"] if side["push_percent"] else None, side["motion"])


def one_of_the_49(rows) -> int | None:
    """The number of the first of the 49 conditions that any row asks for or applies, or None."""
    known = {key(c): c["number"] for c in conditions.build()}
    for row in rows:
        for side in (row["asked"], row["applied"]):
            if key(side) in known:
                return known[key(side)]
    return None


def inputs(rows, mass_kg: float, gravity_m_s2: float) -> dict:
    """What the program is handed for a list of rows, as arrays: the one place a row becomes newtons and radians.

    A push of P% of weight is P / 100 x the robot's mass x gravity, in newtons; its direction is in radians,
    counted anticlockwise from straight ahead. A row with no push has force 0, direction 0 and the usual start."""
    applied = [r["applied"] for r in rows]
    f32, whole = np.float32, np.int32
    return {
        "friction": np.array([a["friction"] for a in applied], f32),
        "force_n": np.array([a["push_percent"] / 100 * mass_kg * gravity_m_s2 for a in applied], f32),
        "direction_rad": np.array([math.radians(a["push_direction_deg"]) if a["push_percent"] else 0.0 for a in applied], f32),
        "start_s": np.array([a["push_start_s"] for a in applied], f32),
        "cut_step": np.array([a["cut_step"] for a in applied], whole),
        "asked": np.array([settled.MOTIONS[a["motion"]] for a in applied], f32).reshape(len(applied), 3),
        "acts": np.array([r["acts"] for r in rows], bool),
        "seeds": np.array([a["seed"] for a in applied], whole),
    }
