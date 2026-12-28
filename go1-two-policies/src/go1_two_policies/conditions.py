"""The 49 conditions: built from the settled numbers, held to what held out and plain mean, and sealed in `conditions.json`.

A condition is held out when it lies outside everything either training run could have drawn: on floor
friction, or by a push that is both longer and carries more momentum than any one kick. It is plain when
it lies inside both training runs' ranges. The list says which is which, and `check` holds the list to
the numbers, so a label cannot say what its values do not.
"""
from __future__ import annotations

from . import records, settled

FILE = "conditions.json"


def _outside(friction: float, percent: int, momentum: float, ranges: dict) -> list[str]:
    """What of a condition lies outside one training run's ranges: `friction`, `push`, both or neither."""
    low, high = ranges["friction"]
    out = [] if low <= friction <= high else ["friction"]
    if percent > 0:
        kick_s, kick_m_s = ranges["longest_kick_s"], ranges["most_kick_momentum_m_s"]
        if kick_s is None or (settled.PUSH_LENGTH_S > kick_s and momentum > kick_m_s):
            out.append("push")
    return out


def condition(number: int, set_: str, block: str, friction: float, percent: int, direction, motion: str) -> dict:
    """One condition, with everything that follows from its values worked out from them."""
    pushed = percent > 0
    momentum = round(percent / 100 * settled.GRAVITY_M_S2 * settled.PUSH_LENGTH_S, 4)
    forward, left, turn = settled.MOTIONS[motion]
    label = f"{number:02d} floor {friction:g}, " + (f"push {percent}% at {direction}" if pushed else "no push")
    if motion != "forward":
        label += f", {motion}"
    return {
        "number": number, "label": label, "set": set_, "block": block, "friction": friction,
        "push_percent": percent, "push_direction_deg": direction if pushed else None,
        "push_start_s": settled.PUSH_START_S if pushed else None, "push_length_s": settled.PUSH_LENGTH_S if pushed else None,
        "push_momentum_m_s": momentum, "motion": motion,
        "asked_forward_m_s": forward, "asked_left_m_s": left, "asked_turn_rad_s": turn,
        "outside_v0": _outside(friction, percent, momentum, settled.TRAINING_RANGES["v0"]),
        "outside_v1": _outside(friction, percent, momentum, settled.TRAINING_RANGES["v1"]),
    }


def build() -> list[dict]:
    """The 49, in order: 37 held out (blocks A, B and C), then 12 plain."""
    rows = [(set_, block, *values) for set_, block, listed in settled.BLOCKS for values in listed]
    return [condition(number, *row) for number, row in enumerate(rows)]


def check(listed) -> None:
    """Hold a list of conditions to what it says of itself. Raises ValueError with the first thing that is wrong.

    There are 49, numbered in order, 37 held out and then 12 plain. Each one's label, momentum, asked motion
    and `outside` lists are the ones its own values give. A held-out condition is outside both training runs,
    and a plain one inside both, with an asked motion neither run went beyond."""
    held, plain = settled.HELD_OUT_CONDITIONS, settled.PLAIN_CONDITIONS
    if not isinstance(listed, list) or len(listed) != held + plain:
        raise ValueError(f"the list does not hold {held + plain} conditions")
    for number, c in enumerate(listed):
        wrong = records._fits(c, records.CONDITION, "")
        if wrong:
            raise ValueError(f"condition {number} is not in the expected form: {wrong}")
        if c["number"] != number:
            raise ValueError(f"condition {c['number']} stands in place {number}")
        if c["set"] != ("held-out" if number < held else "plain") or (c["block"] == "plain") != (c["set"] == "plain"):
            raise ValueError(f"condition {number} is not in the set its place gives")
        made = condition(number, c["set"], c["block"], c["friction"], c["push_percent"], c["push_direction_deg"], c["motion"])
        for key, value in made.items():
            if c[key] != value:
                raise ValueError(f"condition {number} does not agree with its own values: {key}")
        if c["friction"] <= 0:
            raise ValueError(f"condition {number} has no friction")
        if c["set"] == "held-out":
            if not (c["outside_v0"] and c["outside_v1"]):
                raise ValueError(f"condition {number} is called held out, and a training run could have drawn it")
        else:
            if c["outside_v0"] or c["outside_v1"]:
                raise ValueError(f"condition {number} is called plain, and lies outside a training range")
            for ranges in settled.TRAINING_RANGES.values():
                asked = (("asked_forward_m_s", "forward_m_s"), ("asked_left_m_s", "left_m_s"), ("asked_turn_rad_s", "turn_rad_s"))
                if any(abs(c[field]) > ranges[most] for field, most in asked):
                    raise ValueError(f"condition {number} is called plain, and asks for more than training did")
    if len({c["label"] for c in listed}) != len(listed):
        raise ValueError("two conditions have the same label")


def asked(c: dict) -> tuple[float, float, float]:
    """The motion a condition asks for: forward and left in m/s, turn in rad/s."""
    return (c["asked_forward_m_s"], c["asked_left_m_s"], c["asked_turn_rad_s"])


# ---------------------------------------------------------------- the setup check's conditions, and every seed

def cell(friction: float, percent: int) -> int:
    """A published condition's place on the published grid: 20 frictions from 0.05, 20 pushes from 10% of weight."""
    return settled.GRID_PUSHES * (round(friction / settled.GRID_FRICTION_STEP) - 1) + (percent // settled.GRID_PUSH_STEP - 1)


def setup_conditions() -> list[dict]:
    """The twelve published conditions of the setup check, with their place on the grid and the published falls."""
    return [{"friction": friction, "push_percent": percent, "cell": cell(friction, percent), "v0_falls": v0, "v1_falls": v1}
            for friction, percent, v0, v1 in settled.SETUP_CONDITIONS]


SETUP_RUNS = ("v0", "v1", "v0-a", "v0-b")       # the two policies on published seeds, then the first policy twice on fresh ones
RUNS = ("v0", "v1")


def seed(start: int, run: str, place: int, repeat: int, attempt: str = "first", seeds: dict | None = None) -> int:
    """The seed of one rollout. `place` is the condition's number in start 3, and its place among the twelve in start 2."""
    seeds = settled.SEEDS if seeds is None else seeds
    if start == 3:
        name, at = "new", place
    elif run in RUNS:
        name = "setup_published" if attempt == "first" else "repeat_published"
        at = cell(*settled.SETUP_CONDITIONS[place][:2]) if attempt == "first" else place
    else:
        name, at = ("setup_fresh" if attempt == "first" else "repeat_fresh"), place
    return seeds[name]["first"] + seeds[name]["per_condition"] * at + repeat


def expected_rollouts(start: int, attempt: str = "first"):
    """Every rollout a start's file must hold, in order: (run, condition, repeat, seed, twins, turning).

    Rollouts with the same `twins`, condition and repeat ran on the same seed and must have started the same."""
    if attempt not in ("first", "repeat"):
        raise ValueError(f"not an attempt: {attempt!r}")
    if start == 3:
        for run in RUNS:
            for c in build():
                turning = c["motion"] == "turning"
                for j in range(settled.ROLLOUTS_PER_CONDITION):
                    yield run, c["number"], j, seed(3, run, c["number"], j), "new", turning
    elif start == 2:
        for run in SETUP_RUNS:
            published = run in RUNS
            for s in range(len(settled.SETUP_CONDITIONS)):
                for j in range(settled.PUBLISHED_ROLLOUTS if published else settled.SETUP_TWIN_ROLLOUTS):
                    yield run, settled.SETUP_FIRST_CONDITION + s, j, seed(2, run, s, j, attempt), "published" if published else "fresh", False
    else:
        raise ValueError(f"start {start} has no rollout file")


# ---------------------------------------------------------------- the sealed file

def sealed_file(*, policies: dict, code_commit: str, code: str, lock: str, robot_model: str, start_1: str, checks: str,
                policies_list: str, look: str, falls: str) -> dict:
    """`conditions.json`, whole. The arguments are the hashes and the commit it names; everything else is settled."""
    return {
        "format": "go1-two-policies.conditions/1",
        "conditions": build(),
        "training_ranges": settled.TRAINING_RANGES,
        "seeds": settled.SEEDS,
        "salt": settled.SALT,
        "rule": settled.RULE,
        "policies": {v: {"file": f"policies/{v}.f32", "sha256": policies[v]} for v in RUNS},
        "code": {"commit": code_commit, "sha256": code},
        "lock": {"file": "requirements-gpu.lock", "sha256": lock},
        "robot_model": {"file": "robot-model.json", "sha256": robot_model, "menagerie_commit": settled.MENAGERIE_COMMIT},
        "gpu": settled.GPU,
        "prove": settled.PROVE,
        "when_not_a_gain": settled.WHEN_NOT_A_GAIN,
        "setup_check": {
            "conditions": setup_conditions(), "v0_band": settled.SETUP_V0_BAND, "v1_band": settled.SETUP_V1_BAND,
            "one_condition_level": settled.SETUP_ONE_CONDITION_LEVEL, "one_condition_tests": settled.SETUP_ONE_CONDITION_TESTS,
            "twin_level": settled.SETUP_TWIN_LEVEL, "repeats_allowed": settled.SETUP_REPEATS_ALLOWED,
        },
        "start_1": {"checks": settled.START_1_CHECKS, "pass_marks": settled.PASS_MARKS, "result_sha256": start_1, "checks_sha256": checks},
        "files": {"policies_list_sha256": policies_list, "look_sha256": look, "falls_sha256": falls},
    }


def parse(raw: bytes) -> dict:
    """The sealed file's value from its bytes, held to its form. Raises records.WrongForm."""
    return records.parse(raw, records.CONDITIONS, FILE)


def not_as_settled(value: dict) -> str | None:
    """The first field of a sealed file that is not what this code's own settled numbers give, or None.

    The hashes and the commit are the file's own to name. Everything else was written from `settled.py`, which is
    sealed with the code, so a file that differs was not written by this code."""
    ours = sealed_file(policies={v: value["policies"][v]["sha256"] for v in RUNS}, code_commit=value["code"]["commit"],
                       code=value["code"]["sha256"], lock=value["lock"]["sha256"], robot_model=value["robot_model"]["sha256"],
                       start_1=value["start_1"]["result_sha256"], checks=value["start_1"]["checks_sha256"],
                       policies_list=value["files"]["policies_list_sha256"], look=value["files"]["look_sha256"],
                       falls=value["files"]["falls_sha256"])
    for key in ours:
        if records.text(value[key]) != records.text(ours[key]):
            return key
    return None


class Seal:
    """A sealed list that passed every check of the seal: the file's bytes, its value, and the commit that added it.

    The rows of the setup check and of the 49 conditions are made from a `Seal` and from nothing else, and
    the one place that makes a `Seal` is the check of the seal itself, after everything it asks has passed.
    A file read from disk, a path or a look-alike is not one."""

    __slots__ = ("raw", "value", "commit")

    def __init__(self, raw: bytes, commit: str):
        value = parse(raw)
        check(value["conditions"])
        other = not_as_settled(value)
        if other:
            raise ValueError(f"{other} is not what the settled numbers give")
        self.raw, self.value, self.commit = bytes(raw), value, commit

    @property
    def sha256(self) -> str:
        return records.sha256(self.raw)
