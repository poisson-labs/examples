"""Start 1's six checks, read from the arrays that its two batches recorded.

A check passes when every real row that was kept passes it, and enough rows were kept. Beside the real
rows run the plants: rows that were asked one thing and given another. Each plant must fail every part
of the check it is there for, or the check could not have seen the fault it looks for.

Nothing is read of a row at or after the step at which its physics broke down.

What is handed on is a yes or a no for each check, and how many of 200 rollouts of the first policy
walked. That share is the only thing said of how a policy did, and nothing says on which policy, motion
or row a check failed.
"""
from __future__ import annotations

import math

import numpy as np

from . import policy_file, records, rule, settled

MARKS = settled.PASS_MARKS
STEPS = settled.RULE["steps"]


# ---------------------------------------------------------------- the two policies

def sums(arrays, inputs) -> np.ndarray:
    """What a policy works out from its inputs, in plain 32-bit numpy: scaled inputs, three layers with swish, and a last one.

    The last layer gives 24 numbers. The actions are the hyperbolic tangent of the first 12; the others are only used in training."""
    mean, spread, *layers = (np.asarray(a, np.float32) for a in arrays)
    h = (np.asarray(inputs, np.float32) - mean) / spread
    for i in range(0, len(layers), 2):
        h = h @ layers[i] + layers[i + 1]
        if i < len(layers) - 2:
            h = h * (1 / (1 + np.exp(-h)))
    return np.tanh(h[:, :12])


def own_inputs(arrays) -> np.ndarray:
    """Inputs near what a policy was trained on: its own mean, and its own spread times fixed draws."""
    draws = np.random.default_rng(0).standard_normal((settled.POLICY_INPUTS, len(arrays[0]))).astype(np.float32)
    return (arrays[0] + arrays[1] * draws).astype(np.float32)


def _furthest(a, b) -> float:
    return float(np.abs(np.asarray(a, np.float64) - np.asarray(b, np.float64)).max())


def policies_as_recorded(policies: dict, sha256: dict, act) -> dict:
    """Before a batch runs: whether the arrays the program is handed are the recorded policies, act as written, and differ.

    `act(arrays, inputs)` is the policy as the program runs it. The plant is the first policy's arrays offered as the second."""
    within = MARKS["action_within"]
    near = lambda gap: gap <= within                # a gap that is not a number is not near
    is_recorded = lambda arrays, run: records.sha256(policy_file.data(arrays)) == sha256[run]
    acts_as = lambda arrays, run: near(_furthest(act(arrays, own_inputs(policies[run])), sums(policies[run], own_inputs(policies[run]))))
    on_the_first = own_inputs(policies["v0"])
    differ = lambda a, b: _furthest(act(a, on_the_first), act(b, on_the_first)) > within
    first, second = policies["v0"], policies["v1"]
    return {"passed": all(is_recorded(policies[run], run) and acts_as(policies[run], run) for run in policies) and differ(first, second),
            "plant_failed": not is_recorded(first, "v1") and not acts_as(first, "v1") and not differ(first, first)}


def as_handed(arrays, rows: list[dict], policies: dict, sha256: dict) -> dict:
    """At the hand-over of one batch: whether the arrays the program is about to run are the recorded policy of that batch's rows.

    Whose rows they are is read from the rows themselves, not from the choice that picked the arrays. The plant is the
    other policy's arrays offered in their place."""
    whose = {str(row["run"]).split("-")[0] for row in rows}
    run = whose.pop() if len(whose) == 1 else None
    is_recorded = lambda a: run in sha256 and records.sha256(policy_file.data(a)) == sha256[run]
    return {"run": run, "passed": is_recorded(arrays), "plant_failed": not any(is_recorded(a) for name, a in policies.items() if name != run)}


# ---------------------------------------------------------------- one row, read

class _Row:
    """One rollout: what was asked of it, and what was recorded of it up to the step before its physics broke down."""

    def __init__(self, row: dict, out: dict, i: int, angles):
        self.group, self.place, self.asked, self.applied = row["group"], row["place"], row["asked"], row["applied"]
        self.motion = settled.MOTIONS[self.asked["motion"]]
        at = lambda name: np.asarray(out[name][i])
        self.position, self.fed = at("position"), at("fed")
        self.yaw = angles[2][i]
        self.m = rule.measure(self.position[:, 0], self.position[:, 1], self.position[:, 2], angles[0][i], angles[1][i], self.yaw,
                              at("contacts"), at("finite"), self.motion)
        self.outcome = rule.outcome(self.m, self.motion)
        self.broke = self.m["breakdown_step"]
        self.used = self.broke - 1 if self.broke else STEPS                 # the last step that is read
        self.force, self.other = at("force")[:self.used].astype(np.float64), at("other_force")[:self.used]
        self.contacts_read = int(out["contacts_read"][i])
        self.friction = (np.float32(out["friction_low"][i]), np.float32(out["friction_high"][i]))
        self.start = records.start_hash(at("start_qpos"), at("start_qvel"))
        self.last = min(self.m["fall_step"] - 1 if self.m["fall_step"] else STEPS, self.used)     # the last step before a fall or a breakdown

    def fed_as_asked(self) -> bool:
        """The policy was fed the asked motion from step 2 on. The first action is chosen on a motion the simulator draws by itself."""
        return bool(np.all(self.fed[1:self.last] == np.asarray(self.motion, np.float32)))

    def went(self) -> float:
        """How far the robot went the way it was asked to, or, asked to turn, how much it turned that way."""
        forward, left, turn = self.motion
        if turn:
            heading = np.asarray(self.yaw[:self.last], np.float64).tolist()
            return math.copysign(1.0, turn) * sum(math.remainder(b - a, 2 * math.pi) for a, b in zip(heading, heading[1:]))
        way = float(self.yaw[0]) + math.atan2(left, forward)
        gone = np.asarray(self.position[self.last - 1, :2], np.float64) - np.asarray(self.position[0, :2], np.float64)
        return float(gone[0]) * math.cos(way) + float(gone[1]) * math.sin(way)

    def broke_before(self, step: int) -> bool:
        return bool(self.broke) and self.broke < step

    def push(self) -> dict:
        """The parts of the push that can be wrong, each true when it is as asked. The size is worked out here from the asked percent."""
        percent = self.asked["push_percent"]
        size = np.linalg.norm(self.force, axis=1)
        on = np.flatnonzero(size > 0)
        nothing_else = bool(np.all(self.other == 0) and np.all(self.force[:, 2] == 0))
        if not percent:
            return {"none": not len(on) and nothing_else}
        if not len(on):
            return {"first step": False, "steps": False, "size": False, "direction": False, "nothing else": nothing_else}
        first, count = int(on[0]) + 1, len(on)
        newtons = percent / 100 * settled.MASS_KG * settled.GRAVITY_M_S2
        wanted = math.radians(self.asked["push_direction_deg"]) + (float(self.yaw[first - 2]) if first > 1 else math.inf)
        turned = [math.degrees(abs(math.remainder(math.atan2(self.force[k, 1], self.force[k, 0]) - wanted, 2 * math.pi)))
                  if math.isfinite(wanted) else math.inf for k in on]
        return {"first step": first in MARKS["push_first_step"],
                "steps": count in MARKS["push_steps"] and int(on[-1]) - int(on[0]) == count - 1,
                "size": bool(np.all(np.abs(size[on] - newtons) <= MARKS["push_size_within_share"] * newtons)),
                "direction": max(turned) <= MARKS["push_direction_within_deg"], "nothing else": nothing_else}

    def floor(self) -> list[bool]:
        """Whether the lowest and the highest friction met at a foot are the asked one."""
        asked = np.float64(np.float32(self.asked["friction"]))
        return [bool(abs(np.float64(met) - asked) <= MARKS["friction_within"]) for met in self.friction]


def _rows(batch) -> list[_Row]:
    listed, out = batch
    angles = rule.angles(out["quaternion"])
    return [_Row(row, out, i, angles) for i, row in enumerate(listed)]


def _enough(kept: int, of: int) -> bool:
    return kept >= settled.KEPT_SHARE * of


# ---------------------------------------------------------------- the checks

def _two_batches(first: list[_Row], second: list[_Row]) -> bool:
    """The two batches are not one policy run twice: twins that started the same are apart by step 10 in at least half of the pairs."""
    twins = {(r.group, r.place): r for r in second if r.group in (0, 1)}
    pairs = [(r, twins[r.group, r.place]) for r in first if r.group in (0, 1)]
    at = settled.TWIN_STEP
    apart = [min(a.used, b.used) >= at and float(np.linalg.norm(a.position[at - 1].astype(np.float64) - b.position[at - 1])) > settled.TWIN_APART_M
             for a, b in pairs]
    return sum(apart) >= settled.TWIN_APART_SHARE * len(pairs)


def _twins(first: list[_Row], second: list[_Row]) -> dict:
    starts = {(r.group, r.place): r.start for r in first}
    real = [r.start == starts[r.group, r.place] for r in second if r.group in (0, 1)]
    plants = [r.start != starts[1, r.place] for r in second if r.group == 8]
    return {"passed": all(real), "plant_failed": len(plants) == settled.TWIN_PLANT_ROWS and all(plants)}


def _mean_way(rows: list[_Row]) -> float:
    return sum(r.went() for r in rows) / len(rows) if rows else 0.0


def _asked_motion(first: list[_Row], second: list[_Row]) -> dict:
    passed = True
    for batch in (first, second):
        kept = [r for r in batch if r.group in (0, 1, 2) and r.last >= 2]
        passed &= all(r.fed_as_asked() for r in kept)
        passed &= not any(r.broke for r in batch if r.group in (0, 1))
        for motion in settled.MOTIONS:
            walking = [r for r in kept if r.group == 0 and r.asked["motion"] == motion]
            passed &= len(walking) >= settled.MOTION_LEAST_KEPT and _mean_way(walking) > 0
    plants = [r for r in first if r.group == 7 and r.last >= 2]
    kinds = {r.asked["motion"] for r in first if r.group == 7}
    of_kind = lambda motion: [r for r in plants if r.asked["motion"] == motion]
    failed = all(_enough(len(of_kind(motion)), settled.MOTION_PLANT_ROWS) for motion in kinds) and not any(r.fed_as_asked() for r in plants)
    return {"passed": bool(passed), "plant_failed": bool(kinds) and failed and _mean_way(of_kind("backward")) <= 0}


# What each kind of push plant is there for: the applied value that differs, and the parts of the push it must fail.
_PUSH_PLANTS = {"push_direction_deg": "direction", "push_percent": "size", "push_start_s": "first step", "cut_step": "steps"}


def _plant_kind(r: _Row) -> str:
    """Which part of the push a plant is there for."""
    if not r.asked["push_percent"]:
        return "none"
    usual = {**r.asked, "push_start_s": settled.PUSH_START_S, "cut_step": settled.NO_CUT_STEP}
    return next(part for name, part in _PUSH_PLANTS.items() if r.applied[name] != usual[name])


def _kept(r: _Row) -> bool:
    """Whether a row counts for the push and the floor. One that broke down before its push could begin is no fault of either."""
    if r.group in (0, 1):
        return True
    early = r.applied["push_start_s"] < settled.PUSH_START_S
    return not r.broke_before(settled.EARLY_PUSH_EARLIEST_STEP if early else settled.PUSH_EARLIEST_STEP)


def _enough_real(rows: list[_Row]) -> bool:
    """Enough of the first policy's 200 rows were kept, of each slice of the held rows, and of the held rows with no push."""
    slices: dict[tuple, list[bool]] = {}
    for r in rows:
        if r.group == 3:
            slices.setdefault(("direction", r.asked["push_direction_deg"]), []).append(_kept(r))
            slices.setdefault((r.asked["friction"], r.asked["push_percent"]), []).append(_kept(r))
        elif r.group == 4:
            slices.setdefault(("no push",), []).append(_kept(r))
    walking = sum(1 for r in rows if r.group == 2 and _kept(r))
    return walking >= settled.RULE_LEAST_KEPT and bool(slices) and all(_enough(sum(kept), len(kept)) for kept in slices.values())


def _plants(rows: list[_Row], kind, failed) -> bool:
    """Enough plants of each kind were kept, and every one that was kept failed what it is there for."""
    kinds: dict = {}
    for r in rows:
        kinds.setdefault(kind(r), []).append(r)
    return bool(kinds) and all(_enough(sum(_kept(r) for r in listed), len(listed)) and all(failed(r) for r in listed if _kept(r))
                               for listed in kinds.values())


def result(first_batch, second_batch, acted: dict) -> dict:
    """Start 1's result. A batch is its rows and what the program recorded of them; `acted` is what `policies_as_recorded` gave."""
    first, second = _rows(first_batch), _rows(second_batch)
    real = [r for r in (*first, *second) if r.group in (0, 1, 2, 3, 4) and _kept(r)]
    enough = _enough_real(first)
    tried = [r for r in first if r.group == 2]
    walked = sum(1 for r in tried if r.outcome == "walked")
    never_landed = lambda r: {**r.m, **{name: 0 if r.m[name] is not None else None for name in r.m if name.startswith("landings_")}}
    checks = {
        "two policies": {"passed": acted["passed"] and _two_batches(first, second),
                         "plant_failed": acted["plant_failed"] and not _two_batches(first, first)},
        "twins start the same": _twins(first, second),
        "asked motion": _asked_motion(first, second),
        "push": {"passed": enough and all(all(r.push().values()) for r in real),
                 "plant_failed": _plants([r for r in first if r.group == 5], _plant_kind, lambda r: not r.push()[_plant_kind(r)])},
        "floor": {"passed": enough and all(r.contacts_read > 0 and all(r.floor()) for r in real),
                  "plant_failed": _plants([r for r in first if r.group == 6], lambda r: (r.asked["friction"], r.applied["friction"]),
                                          lambda r: r.contacts_read > 0 and not any(r.floor()))},
        "rule": {"passed": walked >= MARKS["rule_least_walked"],
                 "plant_failed": not any(rule.outcome(never_landed(r), r.motion) == "walked" for r in tried)},
    }
    listed = [{"name": name, "passed": bool(checks[name]["passed"]), "plant_failed": bool(checks[name]["plant_failed"])}
              for name in settled.START_1_CHECKS]
    return {"checks": listed, "rule_walked": walked, "rule_of": len(tried), "passed": all(c["passed"] and c["plant_failed"] for c in listed)}
