"""The failure rule: from one rollout's track to its measurements, and from the measurements to an outcome.

A track is 250 stored steps of 0.02 s; step i is the state after the i-th action. A rollout **walked**
when the robot did not fall, every foot left the floor and landed again in the last second, and in
that second it went at least half as far as it was asked to (or, asked to turn, turned at least half
as much without drifting off). Otherwise it **fell** or **stalled**. A rollout in which the
simulator's numbers stopped being finite before any fall has no outcome: physics broke down.

Every measurement is rounded to six decimals before it is compared with a limit or stored, so the
stored number and the judgement made on it cannot differ. The numbers that are stored are worked
out one at a time with Python's own `math` and `round`, which give the same digits on every computer.
"""
from __future__ import annotations

import math

import numpy as np

from . import settled

_R = settled.RULE
STEPS = _R["steps"]
_FIRST = _R["last_second_from_step"] - 1        # index of step 200, where the last second begins
_LAST = STEPS - 1                               # index of step 250
_LAST_SECOND_S = (STEPS - _R["last_second_from_step"]) * _R["step_s"]
_LANDINGS = tuple(f"landings_{foot}" for foot in settled.FEET)


def _six(value: float) -> float:
    """Rounded to six decimals, and never a signed zero."""
    return round(value, settled.PLACES) + 0.0


def angles(quaternion):
    """Roll, pitch and yaw in radians from a quaternion (w, x, y, z), or from many of them along the last axis."""
    q = np.asarray(quaternion, np.float64)
    w, x, y, z = (q[..., k] for k in range(4))
    roll = np.arctan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = np.arcsin(np.clip(2 * (w * y - z * x), -1.0, 1.0))
    yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return roll, pitch, yaw


def measure(x, y, z, roll, pitch, yaw, contacts, finite, asked) -> dict:
    """What the rule measures of one track.

    `x`, `y`, `z` are the body's position in metres and `roll`, `pitch`, `yaw` its angles in radians, one
    number a step. `contacts` holds, for each step, whether each of the four feet is on the floor.
    `finite` is false from the step at which the simulator's state stopped being finite. `asked` is the
    motion asked for: forward and left in m/s, turn in rad/s."""
    finite = np.asarray(finite, bool)
    if finite.shape != (STEPS,):
        raise ValueError(f"a track has {STEPS} steps")
    broke = 0 if finite.all() else int(np.argmin(finite)) + 1
    used = broke - 1 if broke else STEPS         # nothing is read from the breakdown step on
    height = np.asarray(z, np.float64)[:used]
    tilt = np.maximum(np.abs(np.asarray(roll, np.float64)), np.abs(np.asarray(pitch, np.float64)))[:used]

    m = {"fall_step": 0, "breakdown_step": broke, "lowest_body_m": None, "largest_tilt_deg": None}
    if used:
        # Rounding keeps order, so the lowest of the rounded heights is the rounded lowest height.
        m["lowest_body_m"] = _six(float(height.min()))
        m["largest_tilt_deg"] = _six(math.degrees(float(tilt.max())))
        # The steps that could be a fall are picked with room to spare; each is then judged on its rounded numbers.
        near = (height < _R["lowest_body_m"] + 1e-5) | (tilt > math.radians(_R["most_tilt_deg"]) - 1e-6)
        for i in np.flatnonzero(near).tolist():
            if _six(float(height[i])) < _R["lowest_body_m"] or _six(math.degrees(float(tilt[i]))) > _R["most_tilt_deg"]:
                m["fall_step"] = i + 1
                break
    if broke:
        return {**m, "distance_m": None, "turn_rad": None, "drift_m": None, **{name: None for name in _LANDINGS}}

    forward, left, turn = (float(v) for v in asked)
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    heading = np.asarray(yaw, np.float64)
    dx, dy = float(x[_LAST]) - float(x[_FIRST]), float(y[_LAST]) - float(y[_FIRST])
    way = float(heading[0]) + math.atan2(left, forward)      # the asked way, fixed by where the robot faced at step 1
    m["distance_m"] = None if turn else _six(dx * math.cos(way) + dy * math.sin(way))
    last = heading[_FIRST:].tolist()
    m["turn_rad"] = _six(sum(math.remainder(last[i] - last[i - 1], 2 * math.pi) for i in range(1, len(last))))
    m["drift_m"] = _six(math.hypot(dx, dy))
    on = np.asarray(contacts, bool)
    off = _R["off_floor_steps"]
    landed = on[_FIRST + 1:]
    for back in range(1, off + 1):                # on the floor now, and off it at each of the three steps before
        landed = landed & ~on[_FIRST + 1 - back:STEPS - back]
    for foot, name in enumerate(_LANDINGS):
        m[name] = int(landed[:, foot].sum())
    return m


def outcome(m: dict, asked) -> str:
    """`walked`, `fell` or `stalled` from a rollout's measurements, or `error` when physics broke down before any fall."""
    fell, broke = m["fall_step"], m["breakdown_step"]
    if broke and (not fell or broke <= fell):
        return "error"
    if fell:
        return "fell"
    if min(m[name] for name in _LANDINGS) < _R["landings_per_foot"]:
        return "stalled"
    forward, left, turn = asked
    share = _R["share_of_asked"] * _LAST_SECOND_S
    if turn:
        turned = m["turn_rad"] * math.copysign(1.0, turn)
        return "walked" if turned >= abs(turn) * share and m["drift_m"] <= _R["most_drift_m"] else "stalled"
    return "walked" if m["distance_m"] >= math.hypot(forward, left) * share else "stalled"
