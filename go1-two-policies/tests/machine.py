"""A made-up machine for the container: it stands where the simulator stands, and works in plain numpy.

The container is handed one of these in place of the compiled program. `run_batch` takes what the program
takes for 1,600 rows and gives back what the program records, for a made-up robot that does as it is
told: it moves the way it is asked at a speed that depends on the policy, lands each foot every ten
steps, feels the push it is given on steps 102 to 126, and stands on the floor it is given.

What a machine is asked for:
  info()                  the `machine` of a start's record
  packages()              {name: version} of the packages in the image
  model_folders()         {"unitree_go1": folder, "xmls": folder}: the robot model's files
  act(policy, inputs)     the policy's 12 actions for each row of 48 inputs
  run_batch(policy, inputs)   one batch: a dict of arrays, below
  compile_count()         how often `run_batch` was compiled

`policy` is the ten arrays of a policy file, in its order. `inputs` holds `friction`, `force_n`,
`direction_rad`, `start_s`, `cut_step`, `acts`, `seeds` (1,600 each) and `asked` (1,600 x 3).

`run_batch` returns, with [row, step - 1] first: `position` (x3), `quaternion` (x4, w first), `contacts`
(x4, true or false), `fed` (x3), `force` (x3), `other_force`, `finite`; and for each row `friction_low`,
`friction_high`, `contacts_read`, `start_qpos` (x19), `start_qvel` (x18); and `most_contacts`, a whole
number: the fullest the simulator's contact list was.

`faults` change what it does, so that a test can see a check fail:
  edits: [{"run", "group", "places" or "motion", "what", ...}]   one change to some rows of start 1
  act: "no tanh" | "other 12" | "v0 for both"       the policy's function gone wrong
  one_policy: true                                  the first policy drives both batches
  one_start: true                                   every robot starts the same, whatever its seed
  keep: folder                                      each batch's inputs are saved there as inputs-<k>.npz
  compiles: 2                                       the program was compiled again
  contacts: {"batch": n, "count": 32769}            the contact list ran over
  packages: {name: version}, model: {path: bytes}   what the image holds
"""
from __future__ import annotations

import math
import tempfile
from pathlib import Path

import numpy as np

import made_up

STEPS = 250
MOTION_OF = {v: k for k, v in made_up.MOTIONS.items()}


class Machine:
    def __init__(self, folder: Path, **faults):
        self.folder, self.faults = Path(folder), faults
        self.batches = 0
        self.model = None

    # ---- what the image holds
    def info(self) -> dict:
        return dict(made_up.MACHINE)

    def packages(self) -> dict:
        return {**made_up.SIMULATOR_PACKAGES, **made_up.OTHER_PACKAGES, **self.faults.get("packages", {})}

    def model_folders(self) -> dict:
        if self.model is None:
            changed = {k: v.encode() for k, v in self.faults.get("model", {}).items()}
            self.model = made_up.write_model(Path(tempfile.mkdtemp(prefix="go1-made-up-model-")), changed)
        return self.model

    def compile_count(self) -> int:
        return self.faults.get("compiles", 1) if self.batches else 0

    # ---- the policy
    def which(self, policy) -> int:
        """0 or 1 for the two made-up policies; -1 for any other."""
        data = b"".join(np.asarray(a).astype("<f4").tobytes() for a in policy)
        return 0 if data == made_up.policy_bytes(0) else 1 if data == made_up.policy_bytes(1) else -1

    def act(self, policy, inputs):
        how = self.faults.get("act")
        if how == "v0 for both":
            policy = made_up.policy_arrays(0)
        arrays = [np.asarray(a, np.float32) for a in policy]
        if how == "no tanh":
            return made_up.act(arrays, np.asarray(inputs), squash=False)
        if how == "other 12":
            return made_up.act(arrays, np.asarray(inputs), pick=slice(12, 24))
        return made_up.act(arrays, np.asarray(inputs))

    def gain(self, policy) -> float:
        """How fast this policy walks, as a share of what is asked: its own, so two policies part ways."""
        if self.faults.get("one_policy"):
            policy = made_up.policy_arrays(0)
        return 0.8 + 0.15 * (abs(float(np.asarray(policy[0])[0])) % 1.0)

    # ---- one batch
    def run_batch(self, policy, inputs) -> dict:
        number, self.batches = self.batches, self.batches + 1
        f32 = np.float32
        n = len(inputs["seeds"])
        if self.faults.get("keep"):                                         # what the program was handed, for a test to read
            np.savez(Path(self.faults["keep"]) / f"inputs-{self.batches}.npz", **{k: np.asarray(v) for k, v in inputs.items()})
        seeds = np.asarray(inputs["seeds"], np.int64)
        acts = np.asarray(inputs["acts"]).astype(bool)
        asked = np.asarray(inputs["asked"], np.float64)
        t = 0.02 * np.arange(1, STEPS + 1)                                   # step i is at 0.02 i s
        start_seeds = np.zeros_like(seeds) if self.faults.get("one_start") else seeds
        start_qpos = np.stack([np.random.default_rng(int(s)).standard_normal(19) for s in start_seeds]).astype(f32)
        start_qvel = np.zeros((n, 18), f32)
        yaw0 = np.radians((seeds % 360).astype(np.float64))
        gain = self.gain(policy)
        speed = np.hypot(asked[:, 0], asked[:, 1]) * gain * acts
        way = yaw0 + np.arctan2(asked[:, 1], asked[:, 0])
        position = np.zeros((n, STEPS, 3))
        position[:, :, 0] = (speed * np.cos(way))[:, None] * t
        position[:, :, 1] = (speed * np.sin(way))[:, None] * t
        position[:, :, 2] = 0.3
        yaw = yaw0[:, None] + (asked[:, 2] * gain * acts)[:, None] * t
        quaternion = np.zeros((n, STEPS, 4))
        quaternion[:, :, 0], quaternion[:, :, 3] = np.cos(yaw / 2), np.sin(yaw / 2)
        step = np.arange(STEPS)
        gait = np.stack([((step + 3 * foot) % 10) < 5 for foot in range(4)], axis=1)        # on for five steps, off for five
        contacts = np.where(acts[:, None, None], gait[None], True)
        fed = np.repeat(asked[:, None, :], STEPS, axis=1).astype(f32)
        fed[:, 0, :] = f32(0.25)                                             # the first action sees a motion the environment drew
        first = np.rint(np.asarray(inputs["start_s"], np.float64) / 0.02).astype(int) + 1    # 0-based: a push at 2.0 s begins at step 102
        on = (step[None] >= first[:, None]) & (step[None] < first[:, None] + 25) & (step[None] < np.asarray(inputs["cut_step"])[:, None])
        yaw_before = np.take_along_axis(yaw, np.clip(first - 1, 0, STEPS - 1)[:, None], axis=1)[:, 0]
        angle = yaw_before + np.asarray(inputs["direction_rad"], np.float64)
        size = np.asarray(inputs["force_n"], np.float64)
        force = np.zeros((n, STEPS, 3))
        force[:, :, 0] = on * (size * np.cos(angle))[:, None]
        force[:, :, 1] = on * (size * np.sin(angle))[:, None]
        out = {
            "position": position.astype(f32), "quaternion": quaternion.astype(f32), "contacts": contacts.copy(), "fed": fed,
            "force": force.astype(f32), "other_force": np.zeros((n, STEPS), f32), "finite": np.ones((n, STEPS), bool),
            "friction_low": np.asarray(inputs["friction"], f32).copy(), "friction_high": np.asarray(inputs["friction"], f32).copy(),
            "contacts_read": np.full(n, 4 * STEPS, np.int64), "start_qpos": start_qpos, "start_qvel": start_qvel, "most_contacts": 4 * n,
        }
        over = self.faults.get("contacts")
        if over and over["batch"] == number:
            out["most_contacts"] = over["count"]
        run = {0: "v0", 1: "v1"}.get(self.which(policy))
        for edit in self.faults.get("edits", []):
            self.edit(out, edit, run, seeds, asked, yaw0, on)
        return out

    def edit(self, out, edit, run, seeds, asked, yaw0, on):
        """One change to some rows of start 1, found by their seeds: 7,000,000 + 1,000 x group + place."""
        if edit.get("run", run) != run:
            return
        group, place = (seeds - 7_000_000) // 1000, (seeds - 7_000_000) % 1000
        rows = (seeds >= 7_000_000) & (group == edit["group"])
        if "places" in edit:
            rows &= np.isin(place, edit["places"])
        if "motion" in edit:
            rows &= np.all(np.isclose(asked, made_up.MOTIONS[edit["motion"]]), axis=1)
        if "first" in edit:
            rows &= np.cumsum(rows) <= edit["first"]
        if "where" in edit:                                                  # rows by what they were given: friction, and newtons over the weight
            for key, value in edit["where"].items():
                rows &= np.isclose(edit_values(key, out, on), value, rtol=1e-4)
        at = np.flatnonzero(rows)
        what, s = edit["what"], edit.get("step", 1) - 1
        f32 = np.float32
        if what == "breakdown":
            out["finite"][at, s:] = False
        elif what == "fall":
            out["position"][at, s:, 2] = f32(0.1)
        elif what == "wrong way":
            first = out["position"][at, :1, :2]
            out["position"][at, :, :2] = first - (out["position"][at, :, :2] - first)
            yaw = 2 * np.arctan2(out["quaternion"][at, :, 3], out["quaternion"][at, :, 0])
            back = yaw[:, :1] - (yaw - yaw[:, :1])
            out["quaternion"][at, :, 0], out["quaternion"][at, :, 3] = np.cos(back / 2), np.sin(back / 2)
        elif what == "fed":
            out["fed"][at, 1:, :] = np.asarray(made_up.MOTIONS[edit["value"]], f32)
        elif what == "gap":
            out["force"][at, 110, :] = 0
        elif what == "up":
            out["force"][at, 101:126, 2] = f32(1.0)
        elif what == "another body":
            out["other_force"][at, 101:126] = np.linalg.norm(out["force"][at, 101:126], axis=2)
            out["force"][at] = 0
        elif what == "scale force":
            out["force"][at] *= f32(edit["value"])
        elif what == "force":
            out["force"][at, 101:126, 0] = f32(edit["value"])
        elif what == "friction":
            out["friction_low"][at] = out["friction_high"][at] = f32(edit["value"])
        elif what == "friction high":
            out["friction_high"][at] = f32(edit["value"])
        elif what == "friction low":
            out["friction_low"][at] = f32(edit["value"])
        elif what == "no contact":
            out["contacts_read"][at] = 0
        elif what == "no landings":
            out["contacts"][at] = True
        elif what == "start":
            out["start_qpos"][at, 0] += f32(0.5)
        elif what == "facing":                                               # the same push, with the robot turned to face another way
            turn = math.radians(edit["value"]) - yaw0[at]
            c, s_ = np.cos(turn)[:, None], np.sin(turn)[:, None]
            x, y = out["force"][at, :, 0].copy(), out["force"][at, :, 1].copy()
            out["force"][at, :, 0], out["force"][at, :, 1] = c * x - s_ * y, s_ * x + c * y
            yaw = 2 * np.arctan2(out["quaternion"][at, :, 3], out["quaternion"][at, :, 0]) + turn[:, None]
            out["quaternion"][at, :, 0], out["quaternion"][at, :, 3] = np.cos(yaw / 2), np.sin(yaw / 2)
        else:
            raise ValueError(what)


def edit_values(key: str, out, on):
    if key == "friction":
        return out["friction_low"]
    if key == "percent":
        newtons = np.linalg.norm(out["force"], axis=2).max(axis=1)
        return np.rint(100 * newtons / (made_up.MACHINE["mass_kg"] * made_up.MACHINE["gravity_m_s2"]))
    raise ValueError(key)
