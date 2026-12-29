"""The example on Modal: one app for each start, and in it the one function that a container runs.

Nothing here is asked of Modal when this file is loaded. An app lives as long as the command that runs it.
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import sysconfig
import traceback
from pathlib import Path

import modal

from .. import launch, ledger, settled
from . import image

VOLUME = "go1-two-policies"
VOLUME_AT = "/volume"


# What Modal's client reads when it builds an image. Any of them set can build again, or build another image.
BUILD_SETTINGS = ("force_build", "ignore_cache", "image_builder_version", "function_runtime", "function_runtime_debug")


class NotUp(Exception):
    """Modal did not start the app, so no container ran. `str()` is the error's last line."""


def set_to_build_again() -> list[str]:
    """The settings of Modal's client, by name, that are set where it reads them: its file, or the environment."""
    from modal.config import config

    return [name for name in BUILD_SETTINGS if config.get(name)]


def _volume():
    return modal.Volume.from_name(VOLUME, create_if_missing=True, version=2)


# ---------------------------------------------------------------- in the container

class Machine:
    """The simulator, and the image around it. Nothing of either is loaded before it is asked for."""

    def info(self) -> dict:
        told = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"], capture_output=True, text=True,
                              check=True).stdout.strip().splitlines()[0]
        name, driver = (part.strip() for part in told.split(","))
        if "A100" not in name or "80GB" not in name:
            raise RuntimeError(f"this container has a {name}, and the example is run on an {settled.GPU}")
        import jax

        if jax.default_backend() != "gpu":
            raise RuntimeError(f"jax does not see the GPU: it would run on the {jax.default_backend()}")
        from . import runner

        mass, gravity = runner.mass_and_gravity()
        return {"gpu": settled.GPU, "driver": driver, "python": platform.python_version(), "image_id": os.environ.get("MODAL_IMAGE_ID", "not told"),
                "mass_kg": mass, "gravity_m_s2": gravity}

    def packages(self) -> dict:
        """What the image has installed. Modal's own packages lie elsewhere in the container and are not among them."""
        from importlib import metadata

        places = sorted({sysconfig.get_path("purelib"), sysconfig.get_path("platlib")})
        return {found.metadata["Name"]: found.version for found in metadata.distributions(path=places)}

    def model_folders(self) -> dict:
        from . import runner

        return runner.model_folders()

    def act(self, policy, inputs):
        import numpy as np

        from . import policy_net

        return np.asarray(policy_net.act(policy, inputs))

    def run_batch(self, policy, inputs) -> dict:
        from . import runner

        return runner.run_batch(policy, inputs)

    def compile_count(self) -> int:
        from . import runner

        return runner.compile_count()


def work(args: dict) -> str:
    """What the container runs. An error comes back as words, since the launcher's computer may lack the package it is from."""
    try:
        return launch.container(args, folder=Path(image.FOLDER), volume=Path(VOLUME_AT), commit=_volume().commit, machine=Machine(),
                                log=lambda line: print(line, flush=True))
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        return launch.FAILED + launch._last_line(e)


# ---------------------------------------------------------------- on the launcher's computer

def make(start_id: str, start: int, *, files: bool = True):
    """The app of one start, and its function, with every limit held to.

    Without `files` the function has the built image alone, and asks for no file of the folder but the lock file."""
    app = modal.App(ledger.APP + start_id)
    function = app.function(
        image=image.with_the_files() if files else image.installed,
        volumes={VOLUME_AT: _volume()},
        gpu=settled.GPU,
        cpu=(2.0, 2.0),
        memory=(32768, 32768),
        timeout=settled.LIMIT_S[start],
        startup_timeout=settled.STARTUP_LIMIT_S,
        scaledown_window=settled.SCALEDOWN_S,
        max_containers=1,
        retries=0,
    )(work)
    return app, function


def _up(app, then):
    """Start the app, do `then`, and end the app. What goes wrong before the app is up is raised as NotUp.

    Modal's client ends quietly on Ctrl-C while an app is up. It is raised again here, so that the command ends with it.
    The client disconnects while it handles Ctrl-C, and an error of that does not take the place of the Ctrl-C."""
    up, said, interrupted = False, [], False
    try:
        with modal.enable_output(), app.run():
            up = True
            try:
                said.append(then())
            except KeyboardInterrupt:
                interrupted = True
                raise
    except Exception as e:
        if interrupted:
            raise KeyboardInterrupt from e
        if not up:
            raise NotUp(launch._last_line(e)) from e
        if not said:                                        # what the function gave back is not lost to an error at the app's end
            raise
    if not said:
        raise KeyboardInterrupt
    return said[0]


def build(start_id: str) -> None:
    """Build the image: Modal does it as the app starts. No function is called, so no container of ours runs.

    The app holds the image as it is built, without the folder's files laid over it: a start lays them over that same image."""
    app, _ = make(start_id, 1, files=False)
    _up(app, lambda: None)


def run(start_id: str, args: dict) -> str:
    """Run one start to its end, and return what its container said."""
    app, function = make(start_id, args["start"])
    try:
        return _up(app, lambda: function.remote(args))
    except modal.exception.FunctionTimeoutError as e:
        raise TimeoutError(launch._last_line(e)) from None
    except (ConnectionError, modal.exception.ConnectionError) as e:     # Modal's client raises its own error of this name, not Python's
        raise launch.Lost(launch._last_line(e)) from None           # the container was running: not a start that could not be launched


def paths_on_the_volume() -> list[str]:
    """Every path on the volume, written from its top with no first slash, however Modal writes it."""
    return [entry.path.lstrip("/") for entry in _volume().listdir("/", recursive=True)]


def file_on_the_volume(path: str) -> bytes:
    return b"".join(_volume().read_file(path))
