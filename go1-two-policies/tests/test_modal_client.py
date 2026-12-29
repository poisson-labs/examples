"""The launcher against Modal's installed client: its settings, its files, its errors and how its app ends.

Nothing here reaches Modal. A command is run by by_client.py with the launcher's own way to Modal and the client's
own classes, and only the four calls that would reach a server are replaced. Where a test leans on how the client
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


def seen(w, name: str) -> list[dict]:
    at = w.root / "seen" / name
    return [json.loads(line) for line in at.read_text().splitlines()] if at.exists() else []


def ups(w) -> list[dict]:
    """Each app that came up, in order, with what each of its functions' own image asks the client for."""
    return seen(w, "up.jsonl")


def called(w) -> list[dict]:
    """What the function on the GPU was called with, each time it was called."""
    return [call["args"][0] for call in seen(w, "remote.jsonl")]


# ---- a client set to build again

def builds_again(name: str) -> str:
    return (f"Modal's client is set to build images again, or another way ({name}). A build that the ledger does not hold could then "
            "run with this command. Unset it, and run this again.")


SET = [({"MODAL_FORCE_BUILD": "1"}, "", "force_build"), ({"MODAL_IGNORE_CACHE": "true"}, "", "ignore_cache"),
       ({}, "[default]\nforce_build = true\n", "force_build"), ({}, "[default]\nignore_cache = true\n", "ignore_cache"),
       ({"MODAL_IMAGE_BUILDER_VERSION": "2023.12"}, "", "image_builder_version"), ({"MODAL_FUNCTION_RUNTIME": "runc"}, "", "function_runtime"),
       ({"MODAL_FUNCTION_RUNTIME_DEBUG": "1"}, "", "function_runtime_debug"),
       ({}, '[default]\nimage_builder_version = "2023.12"\n', "image_builder_version"), ({}, '[default]\nfunction_runtime = "runc"\n', "function_runtime"),
       ({}, "[default]\nfunction_runtime_debug = true\n", "function_runtime_debug")]


@pytest.mark.parametrize("env, toml, name", SET)
@pytest.mark.parametrize("args, step", [(("image",), "records"), (("start", 1), "image")])
def test_a_command_that_would_build_or_start_is_refused_while_the_client_is_set_to_build_again(at, args, step, env, toml, name):
    w = at(step)
    before = w.kept()
    got = by_client(w, *args, env=env, toml=toml)
    assert got.code == 1 and got.said == world.refusal(builds_again(name)), repr(got)
    assert w.kept() == before and ups(w) == [] and called(w) == []


def test_every_setting_that_is_refused_is_tried_through_a_command():
    assert {name for _, _, name in SET} == set(simulator("app").BUILD_SETTINGS)
    assert {name for _, toml, name in SET if toml} == set(simulator("app").BUILD_SETTINGS)        # each from the client's file too


def test_with_no_such_setting_the_image_is_built(at):
    w = at("records")
    got = by_client(w, "image")
    assert got.code == 0 and got.lines == ["Image ready."], repr(got)
    assert [up["app"] for up in ups(w)] == ["go1-two-policies-image-try-1"]
    assert called(w) == []                              # the app came up and built: no function was called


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
    work = up["functions"]["work"]
    assert {f for f in work["files"] if not f.startswith("/root/go1_two_policies/")} == {"/lock/requirements-gpu.lock"}     # and the package's own code
    assert (work["layers"], work["installed"]) == (0, True) and list(up["functions"]) == ["work"]
    assert called(w) == []
    assert [x["kind"] for x in w.ledger()] == ["set-aside", "built"]


def test_a_start_runs_on_the_image_that_was_built_with_the_files_laid_over_it(at):
    w = at("image")
    got = by_client(w, "start", 1, remote="ctrl-c")
    assert got.code == 130, repr(got)
    (up,) = ups(w)
    work = up["functions"]["work"]
    assert (work["layers"], work["installed"]) == (7, True) and list(up["functions"]) == ["work"]
    outside = {f for f in work["files"] if not f.startswith(("/root/go1_two_policies/", "/example/src/"))}
    assert outside == {"/lock/requirements-gpu.lock", "/example/policies/policies.json", "/example/policies/v0.f32", "/example/policies/v1.f32",
                       "/example/pyproject.toml", "/example/requirements-gpu.in", "/example/august-packages.txt",
                       "/example/requirements-gpu.lock", "/example/robot-model.json"}
    assert "/example/src/go1_two_policies/launch.py" in work["files"]
    assert [(args["start"], args["start_id"]) for args in called(w)] == [(1, "start-1-try-1")]        # the function on the GPU, called once


def test_the_client_lays_local_files_over_an_image_without_building_another():
    import modal._image

    assert "self2._hydrate_from_other(base_image)" in inspect.getsource(modal._image._Image._add_mount_layer_or_copy)


def test_the_client_refuses_a_build_step_on_top_of_files_laid_over_an_image():
    """by_client.py refuses such an image as the client does when it resolves one: these are the client's lines for it."""
    import modal._image

    resolve = inspect.getsource(modal._image._Image._from_args)
    assert "if _do_assert_no_mount_layers:" in resolve and "for image in base_images.values():" in resolve
    assert "image._assert_no_mount_layers()" in resolve
    assert "context_mount_function() if context_mount_function else None" in resolve      # where the files copied into an image come from
    assert "deps=lambda: [base_image, mount]" in inspect.getsource(modal._image._Image._add_mount_layer_or_copy)


def test_a_start_is_refused_while_modals_own_list_shows_an_app_of_this_example_that_is_not_stopped(at):
    w = at("image")
    apps = [{"app_id": "ap-made-up-1", "description": "go1-two-policies-image-try-1", "state": "stopped", "tasks": "0", "created_at": "", "stopped_at": ""},
            {"app_id": "ap-made-up-2", "description": "go1-two-policies-start-1-try-1", "state": "stopping...", "tasks": "1", "created_at": "", "stopped_at": None},
            {"app_id": "ap-made-up-3", "description": "another-app", "state": "deployed", "tasks": "1", "created_at": "", "stopped_at": None}]
    before = w.kept()
    got = by_client(w, "start", 1, apps=apps)
    assert got.code == 1 and got.said == world.refusal(
        "the app go1-two-policies-start-1-try-1 is not stopped yet. Nothing more is started while one still runs: wait until "
        "modal app list shows it as stopped, then run this again."), repr(got)
    assert w.kept() == before and ups(w) == [] and called(w) == []
    apps[1]["state"] = "stopped"
    assert by_client(w, "start", 1, apps=apps, remote="ctrl-c").code == 130
    assert [args["start_id"] for args in called(w)] == ["start-1-try-1"]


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

def test_a_small_force_on_another_body_is_not_lost_beside_the_push(monkeypatch):
    """The runner's own program is run whole, on a made-up environment in place of the simulator, and what `run_batch`
    returns is read: the value under `other_force`, as the wiring reads it."""
    import dataclasses
    from collections import namedtuple

    import jax
    import jax.numpy as jnp
    import numpy as np

    runner = simulator("runner")
    trunk, floor, at_step = 1, 0, 111
    push = jnp.asarray([10.396685, -48.912556, 0.0], jnp.float32)                       # a 40% push, part of the way round

    def pytree(cls):
        return jax.tree_util.register_dataclass(dataclasses.dataclass(cls))

    @pytree
    class Model:
        geom_friction: jax.Array

        def replace(self, **changes):
            return dataclasses.replace(self, **changes)

    @pytree
    class Impl:
        nacon: jax.Array
        contact__geom: jax.Array
        contact__worldid: jax.Array
        contact__friction: jax.Array

    @pytree
    class Data:
        qpos: jax.Array
        qvel: jax.Array
        xfrc_applied: jax.Array
        _impl: Impl

    State = namedtuple("State", "obs info data")

    class Environment:
        mj_model = None
        _feet_geom_id = np.asarray([1, 2, 3, 4])

        def __init__(self):
            self.mjx_model = self._mjx_model = Model(jnp.ones((5, 3), jnp.float32))

        def reset(self, key):
            impl = Impl(jnp.zeros((), jnp.int32), jnp.zeros(2, jnp.int32), jnp.zeros((), jnp.int32), jnp.ones(5, jnp.float32))
            data = Data(jnp.zeros(19, jnp.float32), jnp.zeros(18, jnp.float32), jnp.zeros((4, 6), jnp.float32), impl)
            return State({"state": jnp.zeros(48, jnp.float32)}, {"last_contact": jnp.zeros(4, bool), "step": jnp.zeros((), jnp.int32)}, data)

    class Sweep:
        find_body_id = staticmethod(lambda model: trunk)
        find_floor_geom_id = staticmethod(lambda model: floor)
        init_push_info = staticmethod(lambda state: state)

        @staticmethod
        def push_step(env, state, action, force_n, direction_rad, start_s, body):
            """The push on the trunk, and at one step a force of 0.000001 that the row's direction picks: on another body, or turning the trunk."""
            now = state.info["step"] == at_step
            outside = jnp.zeros((4, 6), jnp.float32).at[body, :3].set(jnp.where(force_n > 0, push, 0.0))
            outside = outside.at[3, 4].add(jnp.where(now & (direction_rad == 1.0), 1e-6, 0.0))
            outside = outside.at[body, 5].add(jnp.where(now & (direction_rad == 2.0), 1e-6, 0.0))
            return State(state.obs, {**state.info, "step": state.info["step"] + 1}, dataclasses.replace(state.data, xfrc_applied=outside))

    environment = Environment()
    monkeypatch.setattr(runner, "environment", lambda: environment)
    monkeypatch.setattr(runner, "_sweep", lambda: Sweep)
    runner._program.cache_clear()
    rows = 3
    inputs = {"seeds": np.arange(rows, dtype=np.uint32), "friction": np.full(rows, 0.6, np.float32), "force_n": np.full(rows, 50.0, np.float32),
              "direction_rad": np.asarray([0.0, 1.0, 2.0], np.float32), "start_s": np.zeros(rows, np.float32),
              "asked": np.zeros((rows, 3), np.float32), "cut_step": np.full(rows, runner.STEPS, np.int32), "acts": np.ones(rows, bool)}
    try:
        out = runner.run_batch(made_up.policy_arrays(0), inputs)
    finally:
        runner._program.cache_clear()
    assert np.allclose(out["force"][:, at_step], np.asarray(push))                      # the push itself is there, in every row
    other = out["other_force"]                                                          # what the runner returns, a row first and a step second
    assert other.shape == (rows, runner.STEPS)
    assert not other[0].any(), other[0].max()
    for row in (1, 2):
        assert other[row, at_step] > 0.0 and not np.delete(other[row], at_step).any(), (row, other[row, at_step])
