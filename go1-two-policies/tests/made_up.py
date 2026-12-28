"""Made-up things for the tests, and every file format written out a second time.

Nothing in this file is a result. Every policy, record, rollout and ledger line the tests use is
made up here, and the name of each says so. The formats are written from their description and not
from the package, so the package's own files can be held to them.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
from pathlib import Path

# ---------------------------------------------------------------- how every file is written


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def text(value) -> str:
    """A JSON file: sorted keys, two spaces, ASCII, no NaN, one newline."""
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n"


def ledger_line(value) -> str:
    """One line of the ledger: the same, with no spaces and no indent."""
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def usd(ten_thousandths: int) -> str:
    return f"{ten_thousandths // 10000}.{ten_thousandths % 10000:04d}"


def cents(dollars: str) -> int:
    whole, _, part = dollars.partition(".")
    return int(whole) * 10000 + int((part + "0000")[:4])


CODE_ROOTS = ("src", "pyproject.toml", "requirements-gpu.in", "august-packages.txt")
FROZEN = tuple(f"src/go1_two_policies/{n}.py" for n in ("settled", "rule", "conditions", "setup_check", "reading"))
IMAGE_FILE = "src/go1_two_policies/simulator/image.py"
POLICY_FILES = ("policies/v0.f32", "policies/v1.f32")


def code_files(folder: Path) -> list[str]:
    """The code files of a folder, as paths with `/`, in byte order."""
    found = []
    for root in CODE_ROOTS:
        at = folder / root
        if at.is_file():
            found.append(root)
        elif at.is_dir():
            found += [p.relative_to(folder).as_posix() for p in at.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return sorted(found, key=lambda p: p.encode())


def listed_sha256(folder: Path, paths) -> str:
    """The hash of a list of files: one line `<sha256>  <path>` each, as `sha256sum` prints them."""
    return sha("".join(f"{sha((folder / p).read_bytes())}  {p}\n" for p in sorted(paths, key=lambda p: p.encode())))


def code_sha256(folder: Path) -> str:
    return listed_sha256(folder, code_files(folder))


# ---------------------------------------------------------------- the 49 conditions

MOTIONS = {"forward": (1.0, 0.0, 0.0), "backward": (-0.75, 0.0, 0.0), "sideways": (0.0, 0.4, 0.0), "turning": (0.0, 0.0, 0.6)}
LIST_SHA256 = "9a056c02f239deeea2e3a59b0e67245e2369a031d12b692644af772a4bbfca74"


def condition(number, set_, block, friction, percent, direction, motion):
    momentum = round(percent / 100 * 9.81 * 0.5, 4)
    pushed = percent > 0
    outside_v0 = (["friction"] if not 0.4 <= friction <= 1.0 else []) + (["push"] if pushed else [])
    outside_v1 = (["friction"] if not 0.1 <= friction <= 1.0 else []) + (["push"] if pushed and momentum > 1.162 else [])
    asked = MOTIONS[motion]
    label = f"{number:02d} floor {friction:g}, " + (f"push {percent}% at {direction}" if pushed else "no push")
    label += "" if motion == "forward" else f", {motion}"
    return {
        "number": number, "label": label, "set": set_, "block": block, "friction": friction,
        "push_percent": percent, "push_direction_deg": direction if pushed else None,
        "push_start_s": 2.0 if pushed else None, "push_length_s": 0.5 if pushed else None,
        "push_momentum_m_s": momentum, "motion": motion,
        "asked_forward_m_s": asked[0], "asked_left_m_s": asked[1], "asked_turn_rad_s": asked[2],
        "outside_v0": outside_v0, "outside_v1": outside_v1,
    }


def conditions() -> list[dict]:
    rows = []
    for percent in (80, 100, 130):
        for direction in (0, 45, 135, 180, 225, 270, 315):
            rows.append(("held-out", "A", 0.6, percent, direction, "forward"))
    for friction in (0.06, 0.08):
        for percent, direction in ((0, None), (30, 0), (30, 270), (60, 270)):
            rows.append(("held-out", "B", friction, percent, direction, "forward"))
    for friction in (1.25, 1.5):
        for percent in (100, 110):
            for direction in (0, 270):
                rows.append(("held-out", "C", friction, percent, direction, "forward"))
    for friction in (0.45, 0.7, 0.95):
        for motion in MOTIONS:
            rows.append(("plain", "plain", friction, 0, None, motion))
    return [condition(i, *row) for i, row in enumerate(rows)]


CONDITIONS = conditions()
HELD_OUT = [c for c in CONDITIONS if c["set"] == "held-out"]
PLAIN = [c for c in CONDITIONS if c["set"] == "plain"]
LABEL = {c["number"]: c["label"] for c in CONDITIONS}


def asked(number: int) -> tuple[float, float, float]:
    c = CONDITIONS[number]
    return (c["asked_forward_m_s"], c["asked_left_m_s"], c["asked_turn_rad_s"])


# The setup check's 12 published conditions: friction, push in % of weight, falls of 32 for each policy.
SETUP = [(0.05, 10, 28, 4), (0.05, 30, 32, 9), (0.10, 10, 11, 0), (0.15, 60, 19, 0), (0.20, 80, 28, 2), (0.30, 70, 14, 0),
         (0.30, 100, 28, 21), (0.50, 80, 14, 0), (0.60, 90, 24, 1), (0.60, 100, 22, 15), (0.80, 100, 14, 7), (1.00, 110, 30, 19)]


def cell(friction: float, percent: int) -> int:
    """A published condition's place on the published grid: 20 frictions from 0.05, 20 pushes from 10%."""
    return 20 * (round(friction / 0.05) - 1) + (percent // 10 - 1)


# The launcher's two sentences about a second try, word for word. Whose yes it takes is written here once.
SECOND_TRY = "A second try is the owner's to allow"
ALLOWS = SECOND_TRY.split()[4]


WHEN_NOT_A_GAIN = [
    "The word on the held-out conditions is not safer.",
    "A plain condition got significantly worse, or the word on the plain conditions is neither no significant change nor safer.",
    "The word on falls only is worse or trade.",
    "Physics broke down in more than 1 in 100 rollouts of a condition.",
    "A check has no stored pass, or its plant passed.",
    "The setup check failed twice.",
]
START_1_CHECKS = ["two policies", "twins start the same", "asked motion", "push", "floor", "rule"]
STORED_CHECKS = ["held-out list", "plain list", "sealed file", "plain arrays", "seeds", "failure rule", "breakdowns",
                 "identical policies", "fails less", "standing still", "nothing worse", "counted conditions", "the cap"]
PASS_MARKS = {"action_within": 0.01, "friction_within": 0.000001, "push_direction_within_deg": 0.5, "push_first_step": [101, 102],
              "push_size_within_share": 0.001, "push_steps": [25, 26], "rule_least_walked": 180, "rule_rollouts": 200}
MENAGERIE_COMMIT = "1b86ece576591213e2b666ebf59508454200ca97"
MEANS = ("Held out from training means: the condition lies outside everything either training run could have drawn, by the "
         "training code's own limits, either on floor friction or by a push that is both longer and carries more momentum than "
         "any one kick; and neither policy had been run on it when the list was published.")


def sealed_file(*, policies, code_commit, code, lock, robot_model, start_1, checks, policies_list, look, falls) -> dict:
    """`conditions.json`, whole. The arguments are the hashes it names."""
    ranges = {"forward_m_s": 1.5, "left_m_s": 0.8, "turn_rad_s": 1.2}
    return {
        "format": "go1-two-policies.conditions/1",
        "conditions": CONDITIONS,
        "training_ranges": {
            "v0": {"friction": [0.4, 1.0], "longest_kick_s": None, "most_kick_momentum_m_s": None, **ranges},
            "v1": {"friction": [0.1, 1.0], "longest_kick_s": 0.2, "most_kick_momentum_m_s": 1.162, **ranges},
        },
        "seeds": {
            "new": {"first": 5000000, "per_condition": 1000},
            "setup_published": {"first": 1000000, "per_condition": 32},
            "setup_fresh": {"first": 6000000, "per_condition": 1000},
            "repeat_published": {"first": 6100000, "per_condition": 32},
            "repeat_fresh": {"first": 6200000, "per_condition": 1000},
            "start_1": {"first": 7000000, "per_condition": 1000},
        },
        "salt": "go1-two-policies-1",
        "rule": {"lowest_body_m": 0.15, "most_tilt_deg": 60.0, "steps": 250, "step_s": 0.02, "last_second_from_step": 200,
                 "off_floor_steps": 3, "landings_per_foot": 1, "share_of_asked": 0.5, "most_drift_m": 0.2,
                 "most_breakdown_share": 0.01},
        "policies": {v: {"file": f"policies/{v}.f32", "sha256": policies[v]} for v in ("v0", "v1")},
        "code": {"commit": code_commit, "sha256": code},
        "lock": {"file": "requirements-gpu.lock", "sha256": lock},
        "robot_model": {"file": "robot-model.json", "sha256": robot_model, "menagerie_commit": MENAGERIE_COMMIT},
        "gpu": "A100-80GB",
        "prove": {"version": "0.7.5", "method": "mcnemar_bh", "level": 0.05, "accepted_change": 0.1, "event": "walked",
                  "second_event": "fell", "counts": "holm_one_sided", "direction": "holm_one_sided_direction"},
        "when_not_a_gain": WHEN_NOT_A_GAIN,
        "setup_check": {
            "conditions": [{"friction": f, "push_percent": p, "cell": cell(f, p), "v0_falls": a, "v1_falls": b} for f, p, a, b in SETUP],
            "v0_band": [226, 302], "v1_band": [44, 112], "one_condition_level": 0.01, "one_condition_tests": 24,
            "twin_level": 0.01, "repeats_allowed": 1,
        },
        "start_1": {"checks": START_1_CHECKS, "pass_marks": PASS_MARKS, "result_sha256": start_1, "checks_sha256": checks},
        "files": {"policies_list_sha256": policies_list, "look_sha256": look, "falls_sha256": falls},
    }


# ---------------------------------------------------------------- seeds


def seed_new(number: int, repeat: int) -> int:
    return 5_000_000 + 1_000 * number + repeat


def seed_setup(run: str, place: int, repeat: int, attempt: str = "first") -> int:
    """`place` is the condition's place among the 12, from 0. Runs v0 and v1 take 32 seeds, v0-a and v0-b 1,000."""
    if run in ("v0", "v1"):
        if attempt == "first":
            return 1_000_000 + 32 * cell(*SETUP[place][:2]) + repeat
        return 6_100_000 + 32 * place + repeat
    return (6_000_000 if attempt == "first" else 6_200_000) + 1_000 * place + repeat


# ---------------------------------------------------------------- made-up rollouts

HEADER = ("run,condition,repeat,seed,start_hash,fall_step,breakdown_step,lowest_body_m,largest_tilt_deg,distance_m,turn_rad,"
          "drift_m,landings_fr,landings_fl,landings_rr,landings_rl")
COLUMNS = HEADER.split(",")


def start_hash_of(seed: int) -> str:
    """A made-up start: 16 hex, the same for every run on the same seed."""
    return sha(f"a made-up start for seed {seed}")[:16]


def six(value) -> str:
    return "" if value is None else f"{value + 0.0:.6f}"


def measurements(outcome: str, motion_asked, variety: int = 0) -> dict:
    """Made-up measurements that give `outcome` by the rule: walked, stalled, fell, error, or fell-then-broke."""
    forward, left, turn = motion_asked
    speed = math.hypot(forward, left)
    m = {"fall_step": 0, "breakdown_step": 0, "lowest_body_m": 0.3, "largest_tilt_deg": 5.0 + variety % 7}
    walk = {"distance_m": None if turn else speed, "turn_rad": abs(turn) * (1 if turn >= 0 else -1), "drift_m": 0.03 if turn else speed,
            "landings_fr": 2, "landings_fl": 3, "landings_rr": 3, "landings_rl": 2}
    if outcome == "walked":
        return {**m, **walk}
    if outcome == "stalled":
        return {**m, **walk, "distance_m": None if turn else 0.1, "turn_rad": 0.05 if turn else 0.0, "drift_m": 0.1}
    if outcome == "fell":
        return {**m, **walk, "fall_step": 110 + variety % 100, "lowest_body_m": 0.08, "largest_tilt_deg": 85.0}
    empty = {k: None for k in walk}
    if outcome == "error":
        return {**m, **empty, "breakdown_step": 150}
    if outcome == "fell-then-broke":
        return {**m, **empty, "fall_step": 120, "breakdown_step": 180, "lowest_body_m": 0.08, "largest_tilt_deg": 85.0}
    raise ValueError(outcome)


def rollout_line(run, number, repeat, seed, start_hash, m) -> str:
    whole = lambda v: "" if v is None else str(v)
    return ",".join([run, str(number), str(repeat), str(seed), start_hash, str(m["fall_step"]), str(m["breakdown_step"])]
                    + [six(m[k]) for k in COLUMNS[7:12]] + [whole(m[k]) for k in COLUMNS[12:]])


def spread(repeat: int, number: int, of: int) -> int:
    """Where a repeat stands among its condition's rollouts: the same in every run, so twins move together."""
    return (repeat * 617 + 13 * number) % of if of == 1000 else (repeat * 13 + number) % of


def outcome_at(place: int, of: int, walked: int, fell: int, broke: int = 0, fell_then_broke: int = 0) -> str:
    """The first `walked` places walk, the next `fell` fall, the last `broke` break down, the rest stall."""
    if place < walked:
        return "walked"
    if place < walked + fell:
        return "fell-then-broke" if place < walked + fell_then_broke else "fell"
    return "error" if place >= of - broke else "stalled"


BASE_HELD_OUT = {"walked": 612, "fell": 150}
BASE_PLAIN = {"walked": 970, "fell": 10}


def start_3_counts(changes: dict | None = None) -> dict:
    """Made-up counts for the 49 conditions: {number: {"v0": {...}, "v1": {...}}}, with `changes` laid over a flat base."""
    counts = {}
    for c in CONDITIONS:
        base = BASE_HELD_OUT if c["set"] == "held-out" else BASE_PLAIN
        counts[c["number"]] = {"v0": dict(base), "v1": dict(base)}
    for number, by_run in (changes or {}).items():
        for run, change in by_run.items():
            counts[number][run] = {**counts[number][run], **change}
    return counts


def start_3_lines(counts: dict) -> list[str]:
    lines = []
    for run in ("v0", "v1"):
        for c in CONDITIONS:
            n = c["number"]
            k = counts[n][run]
            for j in range(1000):
                seed = seed_new(n, j)
                outcome = outcome_at(spread(j, n, 1000), 1000, k["walked"], k["fell"], k.get("broke", 0), k.get("fell_then_broke", 0))
                lines.append(rollout_line(run, n, j, seed, start_hash_of(seed), measurements(outcome, asked(n), j)))
    return lines


def start_2_counts(changes: dict | None = None) -> dict:
    """Made-up counts for the setup check: the published falls for v0 and v1, and v0 against itself."""
    counts = {}
    for s, (_, _, a, b) in enumerate(SETUP):
        counts[s] = {"v0": {"walked": 32 - a, "fell": a}, "v1": {"walked": 32 - b, "fell": b},
                     "v0-a": {"walked": 600, "fell": 250}, "v0-b": {"walked": 600, "fell": 250}}
    for s, by_run in (changes or {}).items():
        for run, change in by_run.items():
            counts[s][run] = {**counts[s][run], **change}
    return counts


def start_2_lines(counts: dict, attempt: str = "first") -> list[str]:
    lines = []
    for run in ("v0", "v1", "v0-a", "v0-b"):
        of = 32 if run in ("v0", "v1") else 1000
        for s in range(12):
            k = counts[s][run]
            for j in range(of):
                seed = seed_setup(run, s, j, attempt)
                outcome = outcome_at(spread(j, s, of), of, k["walked"], k["fell"], k.get("broke", 0))
                lines.append(rollout_line(run, 100 + s, j, seed, start_hash_of(seed), measurements(outcome, MOTIONS["forward"], j)))
    return lines


def rollouts_text(lines: list[str]) -> str:
    return "\n".join([HEADER, *lines]) + "\n"


def gz(text_: str) -> bytes:
    """A rollout file as it is stored: gzip at level 9, with no time and no name in it."""
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=out, mtime=0) as f:
        f.write(text_.encode())
    return out.getvalue()


def ungz(data: bytes) -> str:
    return gzip.decompress(data).decode()


# ---------------------------------------------------------------- batches, as a start leaves them on the volume

BATCH = 1600
BATCHES = {1: 2, 2: 17, 3: 62}


def batch_plan(start: int) -> list[dict]:
    """Which rows of the rollout file each batch holds: {"number", "runs", "rows": [(run, index within the run)...]}."""
    if start == 3:
        plan = []
        for k in range(31):
            for i, run in enumerate(("v0", "v1")):
                plan.append({"number": 2 * k + i, "runs": [run], "rows": [(run, r) for r in range(BATCH * k, min(BATCH * (k + 1), 49000))]})
        return plan
    if start == 2:
        plan = [{"number": 0, "runs": ["v0"], "rows": [("v0", r) for r in range(384)]},
                {"number": 1, "runs": ["v1"], "rows": [("v1", r) for r in range(384)]}]
        twins = [("v0-a", r) for r in range(12000)] + [("v0-b", r) for r in range(12000)]
        for k in range(15):
            rows = twins[BATCH * k:BATCH * (k + 1)]
            plan.append({"number": 2 + k, "runs": sorted({run for run, _ in rows}), "rows": rows})
        return plan
    raise ValueError(start)


def split_by_run(lines: list[str]) -> dict[str, list[str]]:
    by_run: dict[str, list[str]] = {}
    for one in lines:
        by_run.setdefault(one.split(",", 1)[0], []).append(one)
    return by_run


def batch_files(start: int, lines: list[str], start_id: str, conditions_sha256: str) -> dict[str, bytes]:
    """The `.csv` and `.json` of every batch of a start, by path on the volume. The tracks stay made-up hashes."""
    by_run = split_by_run(lines)
    files = {}
    for b in batch_plan(start):
        body = rollouts_text([by_run[run][i] for run, i in b["rows"]])
        entry = {"number": b["number"], "runs": b["runs"], "rollouts": len(b["rows"]), "rows_sha256": sha(body),
                 "tracks_sha256": sha(f"made-up tracks of batch {b['number']} of {start_id}")}
        files[f"{start_id}/batch-{b['number']:03d}.csv"] = body.encode()
        files[f"{start_id}/batch-{b['number']:03d}.json"] = text({**entry, "conditions_sha256": conditions_sha256, "start_id": start_id}).encode()
    return files


def batch_entries(files: dict[str, bytes], start_id: str) -> list[dict]:
    entries = []
    for path in sorted(files):
        if path.startswith(f"{start_id}/") and path.endswith(".json") and "/batch-" in path:
            e = json.loads(files[path])
            entries.append({k: e[k] for k in ("number", "runs", "rollouts", "rows_sha256", "tracks_sha256")})
    return entries


# ---------------------------------------------------------------- the run's record

MACHINE = {"driver": "570.86.15", "gpu": "A100-80GB", "gravity_m_s2": 9.81, "image_id": "im-made-up", "mass_kg": 12.743448,
           "python": "3.12.12"}
SPEED = {"load": 20.0, "first": 108.0, "later": 11.0, "save": 5.0}


def seconds(start: int, speed: dict = SPEED) -> dict:
    n = BATCHES[start]
    return {"load": speed["load"], "batches": [speed["first"]] + [speed["later"]] * (n - 1),
            "saves": [speed["save"]] * (1 if start == 1 else n)}


def seconds_needed(batches: int, speed: dict = SPEED) -> int:
    """What a start needs at start 1's measured speeds, rounded up to a whole second."""
    return math.ceil(round(speed["load"] + speed["first"] + (batches - 1) * speed["later"] + batches * speed["save"], 6))


def start_record(start: int, start_id: str, *, hashes: dict, started_at: str, ended_at: str, code_commit: str,
                 seal_commit=None, conditions_sha256=None, batches=None, speed: dict = SPEED) -> dict:
    """The first part of a start's record, as the container leaves it in `start.json`. `hashes` are what was there."""
    if batches is None:
        batches = [{"number": 0, "runs": ["v0"], "rollouts": 560, "rows_sha256": None, "tracks_sha256": None},
                   {"number": 1, "runs": ["v1"], "rollouts": 168, "rows_sha256": None, "tracks_sha256": None}]
    return {
        "format": "go1-two-policies.start/1", "start": start, "start_id": start_id, "started_at": started_at, "ended_at": ended_at,
        "code_commit": code_commit, "code_sha256": hashes["code"], "settled_sha256": hashes["settled"],
        "seal_commit": seal_commit, "conditions_sha256": conditions_sha256,
        "policies": {v: {"file": f"policies/{v}.f32", "sha256": hashes[v]} for v in ("v0", "v1")},
        "lock_sha256": hashes["lock"], "robot_model_sha256": hashes["robot_model"],
        "machine": MACHINE, "seconds": seconds(start, speed), "batches": batches,
    }


def start_1_result(failed=(), plant_passed=(), walked: int = 197) -> dict:
    checks = [{"name": n, "passed": n not in failed, "plant_failed": n not in plant_passed} for n in START_1_CHECKS]
    return {"checks": checks, "rule_walked": walked, "rule_of": 200,
            "passed": all(c["passed"] and c["plant_failed"] for c in checks)}


def setup_result(attempt: str = "first") -> dict:
    """A setup check that passed, on the published counts themselves."""
    rows = [{"friction": f, "push_percent": p, "v0_now": a, "v0_of": 32, "v0_p": 1.0, "v1_now": b, "v1_of": 32, "v1_p": 1.0} for f, p, a, b in SETUP]
    return {"attempt": attempt, "part_1": {"v0_falls": sum(r["v0_now"] for r in rows), "v1_falls": sum(r["v1_now"] for r in rows), "passed": True},
            "part_2": {"conditions": rows, "passed": True}, "part_3": {"word": "no significant change", "passed": True}, "breakdowns": 0, "passed": True}


def checks_file(code: str, failed=(), plant_passed=(), missing=()) -> dict:
    return {"format": "go1-two-policies.checks/1", "code_sha256": code,
            "checks": [{"name": n, "passed": n not in failed, "plant_failed": n not in plant_passed}
                       for n in STORED_CHECKS if n not in missing]}


def look_file(code_commit: str, rule: str, walked: int = 32) -> dict:
    return {"format": "go1-two-policies.look/1", "condition": "floor 0.6, push 10% at 90, v0", "walked": walked, "of": 32,
            "code_commit": code_commit, "rule_sha256": rule}


def falls_file(code_commit: str, rule: str, passed: bool = True) -> dict:
    return {"format": "go1-two-policies.falls/1",
            "v0": {"published": 8029, "by_rule": 8032, "published_not_by_rule": 0},
            "v1": {"published": 6753, "by_rule": 6753, "published_not_by_rule": 0},
            "passed": passed, "code_commit": code_commit, "rule_sha256": rule}


# ---------------------------------------------------------------- made-up policies, lock file and robot model

SIZES = [(48, 512), (512, 256), (256, 128), (128, 24)]
NUMBERS = 192_504
POLICY_BYTES = 770_016
VECTOR_SHA256 = "6079f0330ff2b90b4fdda0c3776695dcfe0ed97eb14dbf9a87b090b350c8036d"
_policies: dict[int, bytes] = {}


def policy_arrays(which: int):
    """A made-up policy of the real shape: mean, spread, then four layers of weights and offsets."""
    import numpy as np

    r = np.random.default_rng(1000 + which)
    f = np.float32
    arrays = [r.standard_normal(48).astype(f), (0.5 + r.random(48)).astype(f)]
    for size in SIZES:
        arrays += [(r.standard_normal(size) / np.sqrt(size[0])).astype(f), (0.1 * r.standard_normal(size[1])).astype(f)]
    return arrays


def policy_bytes(which: int) -> bytes:
    if which not in _policies:
        _policies[which] = b"".join(a.astype("<f4").tobytes() for a in policy_arrays(which))
        assert len(_policies[which]) == POLICY_BYTES
    return _policies[which]


def act(arrays, inputs, *, squash=True, pick=slice(0, 12)):
    """What a policy works out from its 48 inputs, in 32-bit floats and plain numpy."""
    import numpy as np

    mean, spread, *layers = arrays
    h = (inputs.astype(np.float32) - mean) / spread
    for i in range(4):
        h = h @ layers[2 * i] + layers[2 * i + 1]
        if i < 3:
            h = h / (1 + np.exp(-h))
    out = h[:, pick]
    return np.tanh(out) if squash else out


def policies_list(folder: Path) -> dict:
    listed = {"format": "go1-two-policies.policies/1"}
    for i, v in enumerate(("v0", "v1")):
        listed[v] = {"file": f"policies/{v}.f32", "sha256": sha((folder / f"policies/{v}.f32").read_bytes()),
                     "original": f"runs/made-up-{v}/checkpoints/converged", "original_bytes": 1650000 + i,
                     "original_sha256": sha(f"a made-up original of {v}")}
    return listed


SIMULATOR_PACKAGES = {"playground": "0.2.0", "brax": "0.14.2", "jax": "0.9.2", "mujoco": "3.11.0", "mujoco-mjx": "3.11.0"}
OTHER_PACKAGES = {"numpy": "2.3.5", "pydantic": "2.13.4", "warp-lang": "1.14.0"}


def lock_text(packages: dict | None = None, hashes: bool = True) -> str:
    """A made-up lock file in the form `uv pip compile --generate-hashes` writes."""
    out = ["# A made-up lock file for the tests."]
    for name, version in sorted({**SIMULATOR_PACKAGES, **OTHER_PACKAGES, **(packages or {})}.items()):
        out.append(f"{name}=={version}" + (" \\" if hashes else ""))
        if hashes:
            out.append(f"    --hash=sha256:{sha(f'a made-up wheel of {name} {version}')}")
    return "\n".join(out) + "\n"


MODEL_FILES = {"unitree_go1/go1.xml": b"<mujoco model='made-up go1'/>\n", "unitree_go1/assets/trunk.stl": b"made-up mesh\n",
               "unitree_go1/LICENSE": b"made-up licence text\n", "xmls/scene_mjx_flat_terrain.xml": b"<mujoco model='made-up scene'/>\n",
               "xmls/go1_mjx.xml": b"<mujoco model='made-up go1 mjx'/>\n"}


def write_model(folder: Path, changed: dict | None = None) -> dict[str, Path]:
    """A made-up robot model on disk; returns where its two parts lie."""
    for path, data in {**MODEL_FILES, **(changed or {})}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
    return {"unitree_go1": folder / "unitree_go1", "xmls": folder / "xmls"}


def robot_model(files: dict[str, bytes] | None = None) -> dict:
    files = MODEL_FILES if files is None else files
    listed = [{"path": p, "sha256": sha(files[p])} for p in sorted(files, key=lambda p: p.encode())]
    return {"format": "go1-two-policies.model/1", "menagerie_commit": MENAGERIE_COMMIT, "files": listed,
            "sha256": sha("".join(f"{f['sha256']}  {f['path']}\n" for f in listed))}
