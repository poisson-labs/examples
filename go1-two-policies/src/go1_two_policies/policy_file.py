"""A policy as plain numbers: 192,504 32-bit floats and nothing else.

The file has no header. It holds ten arrays one after the other, each written row by row, little end
first: the mean and the spread of the 48 inputs, then the weights and the offsets of the four layers.
Reading one cannot run anything: the bytes are taken as numbers, and a file of another length, or
with a number that is not finite, is refused.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SHAPES = ((48,), (48,), (48, 512), (512,), (512, 256), (256,), (256, 128), (128,), (128, 24), (24,))
_COUNTS = [int(np.prod(shape)) for shape in SHAPES]
BYTES = 4 * sum(_COUNTS)
SUFFIX = ".f32"


def data(arrays) -> bytes:
    """The bytes of a policy file: its ten arrays, in order. Raises ValueError for arrays that are not a policy's."""
    arrays = [np.asarray(a, dtype="<f4") for a in arrays]
    if [a.shape for a in arrays] != list(SHAPES):
        raise ValueError("these are not the ten arrays of a policy")
    if not all(np.isfinite(a).all() for a in arrays):
        raise ValueError("a policy holds a number that is not finite")
    return b"".join(a.tobytes(order="C") for a in arrays)


def read(path) -> list[np.ndarray]:
    """The ten arrays of a policy file. Raises ValueError for anything that is not one, a missing file among them."""
    at = Path(path)
    refused = ValueError(f"{path} is not a policy file: expected {BYTES:,} bytes of plain numbers.")
    if at.suffix != SUFFIX or not at.is_file() or at.stat().st_size != BYTES:
        raise refused
    try:
        return arrays(at.read_bytes())
    except ValueError:
        raise refused from None


def arrays(data: bytes) -> list[np.ndarray]:
    """The ten arrays held in the bytes of a policy file. Raises ValueError for bytes that are not one."""
    numbers = np.frombuffer(data, dtype="<f4") if len(data) == BYTES else np.empty(0, dtype="<f4")
    if len(numbers) != BYTES // 4 or not np.isfinite(numbers).all():
        raise ValueError(f"these are not the bytes of a policy file: expected {BYTES:,} bytes of plain numbers.")
    parts = np.split(numbers, np.cumsum(_COUNTS)[:-1])
    return [part.reshape(shape).astype(np.float32) for part, shape in zip(parts, SHAPES)]


def write(path, arrays) -> None:
    """Write a policy file. The arrays are held to a policy's shapes before the file is made."""
    if Path(path).suffix != SUFFIX:
        raise ValueError(f"a policy file's name ends in {SUFFIX}")
    raw = data(arrays)
    Path(path).write_bytes(raw)
