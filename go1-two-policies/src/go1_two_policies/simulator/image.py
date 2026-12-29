"""The container's image. No other file defines any part of it.

What is installed is the lock file, every package with its hash. The robot model is fetched by
Playground's own function, which holds it to one commit. Both are done in `fill_image`, because only a
step that runs a function can be held to a number of cores, to a memory size and to a time.

The example's own files are added when a container starts, so a change of them does not build the image again.
"""
import os
import subprocess
import sys

import modal

FOLDER = "/example"                 # where the example's files lie in the container


def fill_image():
    """Runs once, while the image is built. The robot model is fetched by a new Python, one that has what was just installed."""
    subprocess.run("uv pip install --system --require-hashes -r /lock/requirements-gpu.lock".split(), check=True)
    fetch = "from mujoco_playground._src import mjx_env; mjx_env.ensure_menagerie_exists()"
    subprocess.run([sys.executable, "-I", "-c", fetch], check=True)


installed = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git")
    .pip_install("uv==0.14.0")
    .add_local_file("requirements-gpu.lock", "/lock/requirements-gpu.lock", copy=True)
    .run_function(fill_image, cpu=(2.0, 2.0), memory=(32768, 32768), timeout=400)
)


def with_the_files():
    """The image with the example's files, as they are in this folder now."""
    image = installed
    for name in ("src", "policies"):
        image = image.add_local_dir(name, f"{FOLDER}/{name}", copy=False, ignore=["**/__pycache__", "**/__pycache__/**"])
    for name in ("pyproject.toml", "requirements-gpu.in", "august-packages.txt", "requirements-gpu.lock", "robot-model.json", "conditions.json"):
        if name != "conditions.json" or os.path.exists(name):
            image = image.add_local_file(name, f"{FOLDER}/{name}", copy=False)
    return image
