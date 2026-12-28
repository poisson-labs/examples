"""`go1 convert`: the two policies, written as plain numbers.

This is the only file that opens a pickle, and only for this command. A pickle can run code when it is
opened, so it is only ever given our own two checkpoints. Everything after it reads plain numbers.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np

from .. import guards, policy_file, records, settled

# Where each checkpoint lies on the volume of the run that trained it.
ORIGINALS = {"v0": "runs/20260813T155006Z/checkpoints/converged", "v1": "runs/20260818T230622Z-v1/checkpoints/converged"}
LAYERS = 4


def arrays_of(checkpoint) -> list:
    """A checkpoint's policy as ten arrays: the inputs' mean and spread, then each layer's weights and offsets.

    A checkpoint holds what the inputs are scaled by, the policy, and the critic that was only used in training."""
    from brax.io import model

    scaling, policy = model.load_params(str(checkpoint))[:2]
    layers = policy["params"]
    if sorted(layers) != [f"hidden_{i}" for i in range(LAYERS)]:
        raise ValueError(f"the policy's layers are {', '.join(sorted(layers))}")
    found = [scaling.mean["state"], scaling.std["state"]]
    for i in range(LAYERS):
        found += [layers[f"hidden_{i}"]["kernel"], layers[f"hidden_{i}"]["bias"]]
    return [np.asarray(a) for a in found]


def main(v0: str, v1: str) -> int:
    """Write `policies/`, if what is read back from each file acts as the original does, on every input and to the last bit."""
    from .. import cli
    from . import policy_net

    here = cli._here()
    if here is None:
        print(f"Refused: {cli.NOT_HERE}")
        return 1
    inputs = np.random.default_rng(0).standard_normal((settled.POLICY_INPUTS, 48)).astype(np.float32)
    act = lambda arrays: np.asarray(policy_net.act(arrays, inputs)).tobytes()
    value, said = {"format": "go1-two-policies.policies/1"}, []
    with tempfile.TemporaryDirectory() as scratch:
        for run, given in (("v0", v0), ("v1", v1)):
            written = Path(scratch) / f"{run}{policy_file.SUFFIX}"
            try:
                original = Path(given).read_bytes()
                arrays = arrays_of(given)
                policy_file.write(written, arrays)
            except Exception as e:                      # a pickle of something else can fail in any way
                print(f"Refused: {given} is not a checkpoint of this policy: {type(e).__name__}: {e}")
                return 1
            if act(arrays) != act(policy_file.read(written)):
                print(f"{run}: the plain numbers do not act as the original does. Nothing was written.")
                return 4
            value[run] = {"file": guards.POLICIES[run], "sha256": records.file_sha256(written), "original": ORIGINALS[run],
                          "original_sha256": records.sha256(original), "original_bytes": len(original)}
            said.append(f"{run}: {sum(a.size for a in arrays):,} numbers, sha256 {value[run]['sha256']}. "
                        f"Same actions as the original on {len(inputs):,} inputs, bit for bit.")
        if value["v0"]["sha256"] == value["v1"]["sha256"]:
            print("Refused: the two checkpoints hold the same policy.")
            return 1
        for run in ("v0", "v1"):
            at = Path.cwd() / value[run]["file"]
            at.parent.mkdir(exist_ok=True)
            half = at.with_name(at.name + ".part")
            half.write_bytes((Path(scratch) / at.name).read_bytes())
            os.replace(half, at)
    cli._write(Path.cwd() / guards.POLICY_LIST, records.text(value))
    print(*said, sep="\n")
    return 0
