"""What needs jax or modal: the policy as a function, the compile counter, and the settings Modal is asked for.

These run where the simulator's packages are installed. No test here signs in to Modal, builds an image or starts anything.
"""
from __future__ import annotations

import importlib

import pytest

import made_up

pytestmark = pytest.mark.simulator


def simulator(name: str):
    return importlib.import_module(f"go1_two_policies.simulator.{name}")


def inputs_of(arrays):
    """The 1,024 inputs a policy is tried on: its own mean and spread times fixed draws, so that none is far from its training."""
    import numpy as np

    return (arrays[0] + arrays[1] * np.random.default_rng(0).standard_normal((1024, 48)).astype(np.float32)).astype(np.float32)


# ---- the policy as a function

@pytest.mark.parametrize("which", [0, 1])
def test_the_policy_function_gives_the_sums_of_the_plain_arrays(which):
    import numpy as np

    arrays = made_up.policy_arrays(which)
    got = np.asarray(simulator("policy_net").act(arrays, inputs_of(arrays)))
    assert got.shape == (1024, 12) and got.dtype == np.float32
    assert np.abs(got - made_up.act(arrays, inputs_of(arrays))).max() < 1e-5


@pytest.mark.parametrize("how", [{"squash": False}, {"pick": slice(12, 24)}, {"pick": slice(0, 24, 2)}])
def test_a_policy_function_gone_wrong_is_far_from_the_sums(how):
    import numpy as np

    arrays = made_up.policy_arrays(0)
    got = np.asarray(simulator("policy_net").act(arrays, inputs_of(arrays)))
    assert np.abs(got - made_up.act(arrays, inputs_of(arrays), **how)).max() > 0.01


def test_the_two_made_up_policies_differ_by_more_than_the_pass_mark():
    import numpy as np

    v0, v1 = made_up.policy_arrays(0), made_up.policy_arrays(1)
    act = simulator("policy_net").act
    assert np.abs(np.asarray(act(v0, inputs_of(v0))) - np.asarray(act(v1, inputs_of(v0)))).max() > 0.01


def test_a_policy_written_and_read_back_acts_the_same_bit_for_bit(tmp_path):
    import numpy as np

    from go1_two_policies import policy_file

    arrays = made_up.policy_arrays(1)
    policy_file.write(tmp_path / "v1.f32", arrays)
    back = policy_file.read(tmp_path / "v1.f32")
    act = simulator("policy_net").act
    before, after = np.asarray(act(arrays, inputs_of(arrays))), np.asarray(act(back, inputs_of(arrays)))
    assert before.tobytes() == after.tobytes()
    changed = [a.copy() for a in arrays]
    changed[8][5, 3] += np.float32(0.5)                                     # one weight changed
    assert np.asarray(act(changed, inputs_of(arrays))).tobytes() != before.tobytes()


# ---- one compile serves every batch

def test_a_function_that_takes_the_policy_as_an_argument_compiles_once():
    import jax
    import jax.numpy as jnp

    runner = simulator("runner")
    before = runner.compile_count()

    @jax.jit
    @runner.counted
    def step(policy, x):
        return jnp.tanh(x @ policy)

    step(jnp.ones((4, 2)), jnp.ones((3, 4)))
    step(jnp.zeros((4, 2)), jnp.ones((3, 4)))                               # another policy of the same shape: the same program
    step(2 * jnp.ones((4, 2)), jnp.zeros((3, 4)))
    assert runner.compile_count() - before == 1


def test_a_function_that_takes_the_policy_as_a_constant_compiles_twice():
    import jax
    import jax.numpy as jnp

    runner = simulator("runner")
    before = runner.compile_count()

    def program(policy):
        @jax.jit
        @runner.counted
        def step(x):
            return jnp.tanh(x @ policy)                                     # the policy is built into the program
        return step

    program(jnp.ones((4, 2)))(jnp.ones((3, 4)))
    program(jnp.zeros((4, 2)))(jnp.ones((3, 4)))
    assert runner.compile_count() - before == 2


def test_the_real_program_is_counted():
    import inspect

    runner = simulator("runner")
    assert "counted" in inspect.getsource(runner) and callable(runner.run_batch)


# ---- what Modal is asked for

LIMITS = {1: 600, 2: 800, 3: 1700}
SETTINGS = {"gpu": "A100-80GB", "cpu": (2.0, 2.0), "memory": (32768, 32768), "startup_timeout": 300, "scaledown_window": 5, "max_containers": 1,
            "retries": 0}


def asked(start: int, start_id: str) -> dict:
    """Builds the app of one start, with Modal's own classes watched: what the function, the volume and the app were asked for."""
    import modal

    seen = {"functions": [], "volumes": [], "apps": []}
    real_function, real_volume, real_app = modal.App.function, modal.Volume.from_name, modal.App.__init__

    def function(self, *a, **k):
        seen["functions"].append(k)
        return real_function(self, *a, **k)

    def from_name(name, *a, **k):
        seen["volumes"].append((name, k))
        return real_volume(name, *a, **k)

    def init(self, name=None, *a, **k):
        seen["apps"].append(name)
        return real_app(self, name, *a, **k)

    modal.App.function, modal.Volume.from_name, modal.App.__init__ = function, staticmethod(from_name), init
    try:
        simulator("app").make(start_id, start)
    finally:
        modal.App.function, modal.Volume.from_name, modal.App.__init__ = real_function, real_volume, real_app
    return seen


def settings_faults(seen: dict, start: int, start_id: str) -> list[str]:
    faults = []
    if seen["apps"] != [f"go1-two-policies-{start_id}"]:
        faults.append("the app has another name")
    if len(seen["functions"]) != 1:
        return faults + ["the app does not hold one function"]
    k = seen["functions"][0]
    for name, want in {**SETTINGS, "timeout": LIMITS[start]}.items():
        if k.get(name) != want or type(k.get(name)) is not type(want):
            faults.append(f"{name} is not {want!r}")
    for name in ("nonpreemptible", "region", "cloud", "secrets", "schedule", "min_containers", "buffer_containers"):
        if k.get(name):
            faults.append(f"{name} is asked for")
    if seen["volumes"] != [("go1-two-policies", {"create_if_missing": True, "version": 2})]:
        faults.append("the volume is not the example's own")
    mounted = k.get("volumes") or {}
    if len(mounted) != 1:
        faults.append("another volume is mounted")
    return faults


@pytest.mark.check("the cap")
@pytest.mark.parametrize("start", [1, 2, 3])
def test_the_function_is_asked_for_with_every_setting_held(start):
    start_id = f"start-{start}-try-1"
    assert settings_faults(asked(start, start_id), start, start_id) == []


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("name", [*SETTINGS, "timeout"])
def test_a_setting_left_out_is_seen(name):
    seen = asked(3, "start-3-try-1")
    seen["functions"][0].pop(name)
    assert settings_faults(seen, 3, "start-3-try-1") != []


@pytest.mark.plant("the cap")
def test_a_setting_only_asked_for_and_not_held_to_or_an_app_with_another_name_is_seen():
    seen = asked(2, "start-2-try-1")
    assert settings_faults({**seen, "functions": [{**seen["functions"][0], "cpu": 2.0}]}, 2, "start-2-try-1") == ["cpu is not (2.0, 2.0)"]
    assert settings_faults({**seen, "functions": [{**seen["functions"][0], "memory": 32768}]}, 2, "start-2-try-1") == ["memory is not (32768, 32768)"]
    assert settings_faults({**seen, "functions": [{**seen["functions"][0], "timeout": 1700}]}, 2, "start-2-try-1") == ["timeout is not 800"]
    assert settings_faults({**seen, "apps": ["go1-two-policies"]}, 2, "start-2-try-1") == ["the app has another name"]
    assert settings_faults({**seen, "functions": [{**seen["functions"][0], "region": "us-east"}]}, 2, "start-2-try-1") == ["region is asked for"]


def test_the_image_build_is_held_to_two_cores_32_gib_and_400_seconds():
    import modal

    seen = []
    real = modal.Image.run_function

    def run_function(self, fn, *a, **k):
        seen.append((getattr(fn, "__name__", ""), k))
        return real(self, fn, *a, **k)

    modal.Image.run_function = run_function
    try:
        image = importlib.reload(simulator("image"))
    finally:
        modal.Image.run_function = real
    assert seen == [("fill_image", {"cpu": (2.0, 2.0), "memory": (32768, 32768), "timeout": 400})]
    assert image.fill_image.__name__ == "fill_image"
