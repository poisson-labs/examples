"""The failure rule: one track to its measurements, and the measurements to an outcome. Every track here is made up."""
from __future__ import annotations

import math

import pytest

import made_up

N, A, B = 250, 199, 249                      # index i is step i + 1, so A is step 200 and B is step 250
FORWARD, BACKWARD, SIDEWAYS, TURNING = (made_up.MOTIONS[k] for k in ("forward", "backward", "sideways", "turning"))
KEYS = made_up.COLUMNS[5:]


def track(vel=lambda t: (1.0, 0.0), yaw=lambda t: 0.0, feet="trot", z=lambda i: 0.3, tilt=lambda i: 0.0, broke=None, yaw0=0.0):
    """A made-up track: speed in the world at each time, the yaw, how the feet step, the height, the tilt in degrees."""
    x = y = 0.0
    X, Y, W = [], [], []
    for i in range(N):
        t = (i + 1) * 0.02
        vx, vy = vel(t)
        x, y = x + vx * 0.02, y + vy * 0.02
        X.append(x), Y.append(y), W.append(yaw0 + yaw(t))

    def foot(k):
        if feet == "trot":
            return [((i + (0 if k in (0, 3) else 10)) % 20) >= 10 for i in range(N)]
        if feet == "flicker":                # off the floor for one step at a time
            return [(i + 3 * k) % 12 != 0 for i in range(N)]
        if feet == "two off":                # off the floor for two steps at a time
            return [(i + 3 * k) % 12 > 1 for i in range(N)]
        if feet == "three off":
            return [(i + 3 * k) % 12 > 2 for i in range(N)]
        return [True] * N

    feet_ = [foot(k) for k in range(4)]
    return {"x": X, "y": Y, "z": [z(i + 1) for i in range(N)], "roll": [math.radians(tilt(i + 1)) for i in range(N)], "pitch": [0.0] * N, "yaw": W,
            "contacts": [[feet_[k][i] for k in range(4)] for i in range(N)], "finite": [broke is None or i + 1 < broke for i in range(N)]}


def measure(part, t, asked):
    import numpy as np

    return part("rule").measure(np.array(t["x"]), np.array(t["y"]), np.array(t["z"]), np.array(t["roll"]), np.array(t["pitch"]), np.array(t["yaw"]),
                                np.array(t["contacts"]), np.array(t["finite"]), asked)


def judged(part, t, asked) -> str:
    return part("rule").outcome(measure(part, t, asked), asked)


# ---- a second writing of the rule, to compare with, from which one part can be taken out

def r6(v):
    return round(v, 6) + 0.0


def measured(t, asked):
    bad = [i + 1 for i in range(N) if not t["finite"][i]]
    b = bad[0] if bad else 0
    last = b - 1 if b else N
    low = [r6(t["z"][i]) for i in range(last)]
    tilt = [r6(math.degrees(max(abs(t["roll"][i]), abs(t["pitch"][i])))) for i in range(last)]
    falls = [i + 1 for i in range(last) if low[i] < 0.15 or tilt[i] > 60.0]
    m = {"fall_step": falls[0] if falls else 0, "breakdown_step": b, "lowest_body_m": min(low) if low else None,
         "largest_tilt_deg": max(tilt) if tilt else None}
    if b:
        return {**m, **{k: None for k in KEYS[4:]}}
    forward, left, turn = asked
    dx, dy = t["x"][B] - t["x"][A], t["y"][B] - t["y"][A]
    a = t["yaw"][0] + math.atan2(left, forward)
    m["distance_m"] = None if turn else r6(dx * math.cos(a) + dy * math.sin(a))
    m["turn_rad"] = r6(sum(math.remainder(t["yaw"][i] - t["yaw"][i - 1], 2 * math.pi) for i in range(A + 1, B + 1)))
    m["drift_m"] = r6(math.hypot(dx, dy))
    for k, name in enumerate(("fr", "fl", "rr", "rl")):
        c = [row[k] for row in t["contacts"]]
        m[f"landings_{name}"] = sum(1 for i in range(A + 1, B + 1) if c[i] and not (c[i - 1] or c[i - 2] or c[i - 3]))
    return m


def outcome_without(m, asked, out=None) -> str:
    """The outcome by the rule, or by the rule with one part taken out."""
    f, b = m["fall_step"], m["breakdown_step"]
    if out != "breakdown" and b and (out == "fall" or not f or b <= f):
        return "error"
    if b and out == "breakdown":
        return "fell" if f else "walked"
    if out != "fall" and f:
        return "fell"
    if out != "stepping" and min(m[f"landings_{k}"] for k in ("fr", "fl", "rr", "rl")) < 1:
        return "stalled"
    forward, left, turn = asked
    if turn:
        rate = abs(m["turn_rad"]) if out == "sense of the turn" else m["turn_rad"] * math.copysign(1, turn)
        return "walked" if (out == "half the turn" or rate >= abs(turn) / 2) and (out == "drift" or m["drift_m"] <= 0.2) else "stalled"
    d = abs(m["distance_m"]) if out == "sign of the way" else m["distance_m"]
    return "walked" if out == "half the distance" or d >= math.hypot(forward, left) / 2 else "stalled"


def slide(mu, pct, direction, v0=1.0, locked=0.0):
    """The speed of a stiff body: it walks forward at v0 until `locked`, then only slides, pushed from 2.0 to 2.5 s."""
    g, h = 9.81, 0.001
    vx, vy, out = v0, 0.0, []
    for i in range(N * 20):
        t = i * h
        if t >= locked:
            fx = fy = 0.0
            if 2.0 <= t < 2.5:
                fx, fy = pct / 100 * g * math.cos(math.radians(direction)), pct / 100 * g * math.sin(math.radians(direction))
            s = math.hypot(vx, vy)
            if s > 1e-9:
                nx, ny = vx + (fx - mu * g * vx / s) * h, vy + (fy - mu * g * vy / s) * h
                if fx == fy == 0 and nx * vx + ny * vy <= 0:
                    nx = ny = 0.0
                vx, vy = nx, ny
            elif math.hypot(fx, fy) > mu * g:
                vx, vy = fx * h, fy * h
        if (i + 1) % 20 == 0:
            out.append((vx, vy))
    return lambda t: out[min(N - 1, round(t / 0.02) - 1)]


R = math.radians
own = lambda s, deg: (lambda t: (s * math.cos(R(deg)), s * math.sin(R(deg))))       # walks at s along a heading turned by deg
turned = lambda deg: (lambda t: 0.0 if t < 2.0 else R(deg))
W, S = "walked", "stalled"
CASES = [
    ("walks forward at full speed", FORWARD, track(), W),
    ("walks at 0.45 m/s", FORWARD, track(lambda t: (0.45, 0)), S),
    ("stands still", FORWARD, track(lambda t: (0, 0), feet="still"), S),
    ("steps on the spot", FORWARD, track(lambda t: (0, 0)), S),
    ("stiff, floor 0.06, 30% push from behind", FORWARD, track(slide(0.06, 30, 0, 1.0, 2.0), feet="still"), S),
    ("stiff, floor 0.06, 60% push at 270", FORWARD, track(slide(0.06, 60, 270, 1.0, 2.0), feet="still"), S),
    ("the same, body yawed 20 degrees into the slide", FORWARD, track(slide(0.06, 60, 270, 1.0, 2.0), turned(-20), "still"), S),
    ("the same slide, feet chattering for one step", FORWARD, track(slide(0.06, 60, 270, 1.0, 2.0), turned(-20), "flicker"), S),
    ("spun half round, walks its own way", FORWARD, track(own(1, 180), turned(180)), S),
    ("spun a quarter round, walks its own way", FORWARD, track(own(1, 90), turned(90)), S),
    ("walks in circles", FORWARD, track(lambda t: (math.cos(0.6 * t), math.sin(0.6 * t)), lambda t: 0.6 * t), S),
    ("asked back, stands still", BACKWARD, track(lambda t: (0, 0), feet="still"), S),
    ("asked back, walks forward", BACKWARD, track(lambda t: (0.75, 0)), S),
    ("asked back, walks back", BACKWARD, track(lambda t: (-0.75, 0)), W),
    ("asked left, walks right", SIDEWAYS, track(lambda t: (0, -0.4)), S),
    ("asked left, walks left", SIDEWAYS, track(lambda t: (0, 0.4)), W),
    ("asked to turn, turns", TURNING, track(lambda t: (0.03, 0), lambda t: 0.6 * t), W),
    ("asked to turn, turns the wrong way", TURNING, track(lambda t: (0, 0), lambda t: -0.6 * t), S),
    ("asked to turn, spins at 3 rad/s skidding at 1.5 m/s", TURNING, track(lambda t: (1.5, 0), lambda t: 3 * t), S),
    ("asked to turn, carried round with stiff legs", TURNING, track(lambda t: (0, 0), lambda t: 0.6 * t, "still"), S),
    ("falls at 1 s and gets up", FORWARD, track(z=lambda i: 0.1 if 50 <= i < 60 else 0.3), "fell"),
    ("tips over at 1 s and gets up", FORWARD, track(tilt=lambda i: 75.0 if 50 <= i < 60 else 2.0), "fell"),
    ("physics breaks down at 3 s", FORWARD, track(broke=150), "error"),
    ("falls at 1 s, and physics breaks down at 3 s", FORWARD, track(z=lambda i: 0.1 if i >= 50 else 0.3, broke=150), "fell"),
    ("after a hard shove, turned 30 degrees, full speed", FORWARD, track(own(1, 30), turned(30)), W),
    ("turned 45 degrees, 0.8 m/s", FORWARD, track(own(0.8, 45), turned(45)), W),
    ("turned 55 degrees, full speed", FORWARD, track(own(1, 55), turned(55)), W),
    ("steps forward at 1.0 while still carried sideways at 1.47", FORWARD, track(lambda t: (1, -1.47)), W),
    ("starts out facing 100 degrees, walks that way", FORWARD, track(own(1, 100), yaw0=R(100)), W),
    ("starts out facing 100 degrees, asked left, walks its left", SIDEWAYS, track(own(0.4, 190), yaw0=R(100)), W),
]


@pytest.mark.check("failure rule")
@pytest.mark.parametrize("name, asked, t, want", CASES, ids=[c[0] for c in CASES])
def test_each_made_up_track_gets_its_outcome(part, name, asked, t, want):
    assert judged(part, t, asked) == want
    assert outcome_without(measured(t, asked), asked) == want               # and the second writing agrees


PARTS = ["breakdown", "fall", "stepping", "half the distance", "sign of the way", "half the turn", "sense of the turn", "drift"]


@pytest.mark.plant("failure rule")
@pytest.mark.parametrize("out", PARTS)
def test_a_rule_with_one_part_taken_out_gets_a_track_wrong_that_the_rule_gets_right(part, out):
    wrong = [name for name, asked, t, want in CASES if outcome_without(measured(t, asked), asked, out) != want]
    assert wrong, f"no track tells a rule without {out} from the rule"
    for name, asked, t, want in CASES:
        if name in wrong:
            assert judged(part, t, asked) == want, name


@pytest.mark.plant("failure rule")
def test_the_way_is_fixed_at_the_first_step_and_not_at_step_200(part):
    t = track(own(1, 90), turned(90))                                       # turned a quarter round at 2 s, then walks its own way
    assert judged(part, t, FORWARD) == S
    assert measure(part, t, FORWARD)["distance_m"] == pytest.approx(0.0, abs=1e-6)
    m = dict(measured(t, FORWARD))
    a = t["yaw"][A]                                                         # read at step 200, it would count as a full walk
    assert r6((t["x"][B] - t["x"][A]) * math.cos(a) + (t["y"][B] - t["y"][A]) * math.sin(a)) == 1.0 and m["distance_m"] != 1.0


# ---- the measurements, to the last digit

@pytest.mark.check("failure rule")
def test_the_measurements_are_the_recorded_ones_to_the_last_digit(part):
    import random

    rng = random.Random(7)
    tracks = [(asked, t) for _, asked, t, _ in CASES]
    for k in range(40):                                                     # made-up tracks with every number uneven
        asked = [FORWARD, BACKWARD, SIDEWAYS, TURNING][k % 4]
        v, w, y0 = (rng.uniform(-1.5, 1.5), rng.uniform(-1, 1)), rng.uniform(-4, 4), rng.uniform(-3.1, 3.1)
        z0, lean = rng.uniform(0.12, 0.4), rng.uniform(0, 70)
        t = track(lambda t, v=v: v, lambda t, w=w: w * t, ["trot", "flicker", "two off", "three off", "still"][k % 5],
                  z=lambda i, z0=z0: z0 + 0.0003 * i, tilt=lambda i, lean=lean: lean * i / 250, broke=[None, None, 1, 2, 120][k % 5], yaw0=y0)
        tracks.append((asked, t))
    for asked, t in tracks:
        got, want = measure(part, t, asked), measured(t, asked)
        assert set(got) == set(KEYS)
        for key in KEYS:
            assert got[key] == want[key] and type(got[key]) is type(want[key]), (key, got[key], want[key])


@pytest.mark.plant("failure rule")
def test_a_turn_is_summed_the_short_way_round(part):
    t = track(lambda t: (0, 0), lambda t: 0.6 * t, yaw0=R(25))
    wrapped = dict(t, yaw=[math.remainder(v, 2 * math.pi) for v in t["yaw"]])     # the yaw as a simulator gives it: it jumps from pi to -pi
    jumps = [i for i in range(1, N) if abs(wrapped["yaw"][i] - wrapped["yaw"][i - 1]) > 6]
    assert len(jumps) == 1 and A < jumps[0] <= B                            # the jump falls inside the last second
    m = measure(part, wrapped, TURNING)
    assert m["turn_rad"] == 0.6 and judged(part, wrapped, TURNING) == W
    assert r6(wrapped["yaw"][B] - wrapped["yaw"][A]) != 0.6                 # the plain difference would call it a turn the other way


@pytest.mark.plant("failure rule")
def test_a_landing_needs_three_steps_off_the_floor(part):
    two, three = track(feet="two off"), track(feet="three off")
    assert [measure(part, two, FORWARD)[f"landings_{k}"] for k in ("fr", "fl", "rr", "rl")] == [0, 0, 0, 0]
    assert judged(part, two, FORWARD) == S
    assert min(measure(part, three, FORWARD)[f"landings_{k}"] for k in ("fr", "fl", "rr", "rl")) >= 4
    assert judged(part, three, FORWARD) == W


@pytest.mark.check("failure rule")
def test_landings_count_only_steps_201_to_250_and_look_back_three_steps(part):
    def stepping(at):                                                       # one foot off the floor for three steps, landing at step `at`
        t = track()
        for row in t["contacts"]:
            row[0] = True
        for i in (at - 4, at - 3, at - 2):
            t["contacts"][i][0] = False
        return t
    assert measure(part, stepping(201), FORWARD)["landings_fr"] == 1        # off at 198, 199 and 200; on at 201
    assert measure(part, stepping(200), FORWARD)["landings_fr"] == 0        # landed at step 200: before the last second
    assert measure(part, stepping(250), FORWARD)["landings_fr"] == 1


@pytest.mark.check("failure rule")
@pytest.mark.plant("failure rule")
def test_a_number_is_rounded_to_six_places_before_it_is_judged(part):
    cases = [
        (track(z=lambda i: 0.1499996), 0, "walked"), (track(z=lambda i: 0.1499994 if i == 9 else 0.3), 9, "fell"),
        (track(z=lambda i: 0.15), 0, "walked"), (track(tilt=lambda i: 60.0000004), 0, "walked"), (track(tilt=lambda i: 60.0), 0, "walked"),
        (track(tilt=lambda i: 60.0000006 if i == 30 else 0.0), 30, "fell")]
    for t, fall, want in cases:
        m = measure(part, t, FORWARD)
        assert m["fall_step"] == fall and part("rule").outcome(m, FORWARD) == want
    pitched = track()
    pitched["pitch"][40] = -math.radians(61)                                # the larger of the two tilts, whichever way it leans
    assert measure(part, pitched, FORWARD)["fall_step"] == 41


@pytest.mark.check("failure rule")
@pytest.mark.plant("failure rule")
def test_meeting_a_limit_exactly_passes_and_just_under_it_does_not(part):
    walk = {"fall_step": 0, "breakdown_step": 0, "lowest_body_m": 0.3, "largest_tilt_deg": 1.0, "distance_m": 0.5, "turn_rad": 0.0, "drift_m": 0.5,
            "landings_fr": 1, "landings_fl": 1, "landings_rr": 1, "landings_rl": 1}
    outcome = part("rule").outcome
    assert outcome(walk, FORWARD) == W and outcome({**walk, "distance_m": 0.499999}, FORWARD) == S
    assert outcome({**walk, "distance_m": 0.375}, BACKWARD) == W and outcome({**walk, "distance_m": 0.374999}, BACKWARD) == S
    assert outcome({**walk, "distance_m": 0.2}, SIDEWAYS) == W and outcome({**walk, "distance_m": 0.199999}, SIDEWAYS) == S
    turn = {**walk, "distance_m": None, "turn_rad": 0.3, "drift_m": 0.2}
    assert outcome(turn, TURNING) == W and outcome({**turn, "turn_rad": 0.299999}, TURNING) == S and outcome({**turn, "drift_m": 0.200001}, TURNING) == S
    assert outcome({**turn, "turn_rad": -0.3}, (0.0, 0.0, -0.6)) == W and outcome({**turn, "turn_rad": 0.3}, (0.0, 0.0, -0.6)) == S
    assert outcome({**walk, "landings_rr": 0}, FORWARD) == S
    assert outcome({**walk, "fall_step": 250}, FORWARD) == "fell"
    broke = {**walk, **{k: None for k in KEYS[4:]}, "breakdown_step": 150}
    assert outcome(broke, FORWARD) == "error" and outcome({**broke, "fall_step": 149}, FORWARD) == "fell"


@pytest.mark.check("failure rule")
def test_nothing_is_read_from_the_breakdown_step_on(part):
    t = track(z=lambda i: 0.05 if i >= 150 else 0.3, broke=150)             # it lies on the floor only once the numbers have broken down
    m = measure(part, t, FORWARD)
    assert (m["fall_step"], m["breakdown_step"], m["lowest_body_m"]) == (0, 150, 0.3)
    assert [m[k] for k in KEYS[4:]] == [None] * 7
    first = measure(part, track(broke=1), FORWARD)
    assert (first["breakdown_step"], first["lowest_body_m"], first["largest_tilt_deg"]) == (1, None, None)


@pytest.mark.check("failure rule")
def test_roll_pitch_and_yaw_come_from_the_quaternion(part):
    import numpy as np

    def quaternion(roll, pitch, yaw):
        cr, sr, cp, sp, cy, sy = math.cos(roll / 2), math.sin(roll / 2), math.cos(pitch / 2), math.sin(pitch / 2), math.cos(yaw / 2), math.sin(yaw / 2)
        return [cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy, cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy]
    for want in [(0.0, 0.0, 0.0), (0.3, -0.2, 2.5), (-1.2, 0.4, -3.0), (0.0, 1.2, 0.7)]:
        got = part("rule").angles(np.array(quaternion(*want)))
        assert [float(v) for v in got] == pytest.approx(want, abs=1e-9)
    many = part("rule").angles(np.array([quaternion(0.1, 0.2, 0.3), quaternion(0.0, 0.0, 1.0)]))
    assert [float(v) for v in many[2]] == pytest.approx([0.3, 1.0], abs=1e-9)
