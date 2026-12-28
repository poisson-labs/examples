"""The launcher against Modal's installed client: its settings, its files, its errors and how its app ends.

Nothing here reaches Modal. A command is run by by_client.py with the launcher's own way to Modal and the client's
own classes, and only the three calls that would reach a server are replaced. Where a test leans on how the client
behaves, the client's source is read for the lines that make it so, so a later client that behaves otherwise fails here.
"""
from __future__ import annotations

import importlib
import inspect
import json
import re
import subprocess
import sys

import pytest

import made_up
import world

pytestmark = pytest.mark.simulator

KEPT = "Nothing of this start is kept."


def simulator(name: str):
    return importlib.import_module(f"go1_two_policies.simulator.{name}")


def by_client(w, *args, env: dict | None = None, toml: str = "", **script) -> world.Result:
    """One `go1` command in a world, with Modal's client as it is installed and no server."""
    config = w.root / "modal.toml"
    config.write_text(toml)
    e = {k: v for k, v in w.env().items() if not k.startswith("MODAL_")}
    e.update({"MODAL_CONFIG_PATH": str(config), "MODAL_SERVER_URL": "http://127.0.0.1:9", **(env or {})})
    cmd = [sys.executable, str(world.TESTS / "by_client.py"), str(w.root / "seen"), json.dumps(script), "--", *map(str, args)]
    return world.Result(subprocess.run(cmd, cwd=w.folder, env=e, capture_output=True, text=True, timeout=900))


def ups(w) -> list[dict]:
    """Each app that came up, in order."""
    at = w.root / "seen" / "up.jsonl"
    return [json.loads(line) for line in at.read_text().splitlines()] if at.exists() else []


# ---- a client set to build again

def builds_again(name: str) -> str:
    return (f"Modal's client is set to build images again, or another way ({name}). A build that the ledger does not hold could then "
            "run with this command. Unset it, and run this again.")


SET = [({"MODAL_FORCE_BUILD": "1"}, "", "force_build"), ({"MODAL_IGNORE_CACHE": "true"}, "", "ignore_cache"),
       ({}, "[default]\nforce_build = true\n", "force_build"), ({}, "[default]\nignore_cache = true\n", "ignore_cache"),
       ({"MODAL_IMAGE_BUILDER_VERSION": "2023.12"}, "", "image_builder_version"), ({"MODAL_FUNCTION_RUNTIME": "runc"}, "", "function_runtime")]


@pytest.mark.parametrize("env, toml, name", SET)
@pytest.mark.parametrize("args, step", [(("image",), "records"), (("start", 1), "image")])
def test_a_command_that_would_build_or_start_is_refused_while_the_client_is_set_to_build_again(at, args, step, env, toml, name):
    w = at(step)
    before = w.kept()
    got = by_client(w, *args, env=env, toml=toml)
    assert got.code == 1 and got.said == world.refusal(builds_again(name)), repr(got)
    assert w.kept() == before and ups(w) == []


def test_with_no_such_setting_the_image_is_built(at):
    w = at("records")
    got = by_client(w, "image")
    assert got.code == 0 and got.lines == ["Image ready."], repr(got)
    assert [up["app"] for up in ups(w)] == ["go1-two-policies-image-try-1"]


def test_the_settings_refused_are_the_ones_the_client_reads_when_it_builds():
    import modal._image

    read = set(re.findall(r'config\.get\(\s*"([a-z_]+)"', inspect.getsource(modal._image)))
    not_of_a_build = {"image_id", "environment"}        # the image a container runs in, and the environment's name
    assert read - not_of_a_build == set(simulator("app").BUILD_SETTINGS)
    assert {"force_build", "ignore_cache"} <= set(simulator("app").BUILD_SETTINGS)


# ---- what the image is built from

def test_the_image_is_built_from_the_lock_file_and_asks_the_client_for_no_other_record(at):
    w = at("code")
    w.switch("run", new=True)
    w.put("requirements-gpu.lock", made_up.lock_text())
    w.commit("the lock file")
    got = by_client(w, "image")
    assert got.code == 0 and got.lines == ["Image ready."], repr(got)
    (up,) = ups(w)
    assert "/lock/requirements-gpu.lock" in up["files"]
    assert [f for f in up["files"] if "policies" in f or "robot-model" in f or "conditions" in f] == []
    assert up["functions"] == {"work": {"layers": 0, "installed": True}}
    assert [x["kind"] for x in w.ledger()] == ["set-aside", "built"]


def test_a_start_runs_on_the_image_that_was_built_with_the_files_laid_over_it(at):
    w = at("image")
    got = by_client(w, "start", 1, remote="ctrl-c")
    assert got.code == 130, repr(got)
    (up,) = ups(w)
    assert up["functions"] == {"work": {"layers": 7, "installed": True}}
    assert "/example/policies/v0.f32" in up["files"] and "/example/robot-model.json" in up["files"]


def test_the_client_lays_local_files_over_an_image_without_building_another():
    import modal._image

    assert "self2._hydrate_from_other(base_image)" in inspect.getsource(modal._image._Image._add_mount_layer_or_copy)


# ---- the build's start-up limit

def test_the_images_set_aside_covers_the_start_up_the_client_gives_its_build(part):
    import modal
    import modal._functions

    assert "startup_timeout" not in inspect.signature(modal.Image.run_function).parameters            # a build cannot be given one
    assert "startup_timeout" not in inspect.getsource(modal._image._Image.run_function)
    assert "startup_timeout_secs=startup_timeout or timeout_secs" in inspect.getsource(modal._functions)   # so it is the build's limit again
    settled, limit = part("settled"), 400
    assert settled.LIMIT_S[0] == limit and settled.SET_ASIDE_S[0] == limit + limit + 114
    assert part("ledger").set_aside_units(0) == 900


# ---- how an app ends

def test_the_client_disconnects_while_it_handles_ctrl_c():
    import modal.runner

    text = inspect.getsource(modal.runner._run_app)
    handling = text[text.index("except KeyboardInterrupt as e:"):]
    assert "await _status_based_disconnect(" in handling[:handling.index("return")]


def test_ctrl_c_stays_ctrl_c_when_closing_the_app_fails_too(at):
    w = at("setup")
    got = by_client(w, "start", 3, remote="ctrl-c", closing="fails")
    assert got.code == 130 and len(got.lines) == 2, repr(got)


def test_ctrl_c_ends_the_command_when_the_app_closes_well(at):
    w = at("setup")
    got = by_client(w, "start", 3, remote="ctrl-c")
    assert got.code == 130 and len(got.lines) == 2, repr(got)


def test_the_clients_connection_error_is_not_pythons():
    import modal
    from modal._utils import grpc_utils

    assert grpc_utils.ConnectionError is modal.exception.ConnectionError
    assert not issubclass(modal.exception.ConnectionError, ConnectionError)


def test_the_clients_own_connection_error_while_the_container_runs_is_told_as_a_lost_network(at):
    w = at("setup")
    got = by_client(w, "start", 3, remote="lost")
    assert got.code == 3, repr(got)
    assert " ".join(" ".join(got.lines[2:]).split()) == (
        "The launcher lost Modal while the container ran: ConnectionError: Deadline exceeded " + KEPT + " Its $2.0360 stays set aside. "
        + made_up.SECOND_TRY + ': go1 usage <dollars> "<what happened, and what changed>" --again 3')


# ---- the force on other bodies

def test_a_small_force_on_another_body_is_not_lost_beside_the_push():
    import jax.numpy as jnp

    runner = simulator("runner")
    line = re.search(r"^\s*other = (.+)$", inspect.getsource(runner), re.M)[1]         # the program's own line

    def other(outside, trunk: int):
        return eval(line, vars(runner), {"outside": outside, "force": outside[:, trunk, :3], "trunk": trunk})

    push = jnp.asarray([10.396685, -48.912556, 0.0], jnp.float32)                       # a 40% push, part of the way round
    outside = jnp.zeros((3, 4, 6), jnp.float32).at[:, 1, :3].set(push)
    assert [float(x) for x in other(outside, 1)] == [0.0, 0.0, 0.0]
    planted = outside.at[1, 3, 4].set(1e-6).at[2, 1, 5].set(1e-6)                       # on another body, and a turning force on the trunk
    got = [float(x) for x in other(planted, 1)]
    assert got[0] == 0.0 and got[1] > 0.0 and got[2] > 0.0, got
