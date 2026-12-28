"""One batch of rollouts in the simulator, as one compiled program.

It is the published sweep's runner, with what differs between rollouts handed to it: the policy, the
floor's friction, the push, the asked motion and the seed. The environment is Playground's
`Go1JoystickFlatTerrain` with its default settings. The push is made by the sweep's own file, under
`copied/`, which is not changed.

The loop over the steps is outside and the mapping over the rollouts inside, because the simulator
keeps the contacts of all rollouts in one shared list. That list is read after each step.

The first action of every rollout is chosen on an asked motion that the environment draws by itself:
its reset builds the policy's input before the asked motion can be set. The published sweep ran the
same way, and it is the same for both policies.
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np

from .. import settled
from . import policy_net

ENVIRONMENT = "Go1JoystickFlatTerrain"
STEPS = settled.RULE["steps"]
NEVER = 10_000                      # the environment draws a new asked motion after this many steps: not within a rollout
_traced = 0


def counted(program):
    """The function, counted each time jax compiles it: its Python body runs only then."""
    @functools.wraps(program)
    def body(*args):
        global _traced
        _traced += 1
        return program(*args)
    return body


def compile_count() -> int:
    return _traced


def model_folders() -> dict:
    """Where the robot model's files lie on this computer. Playground fetches its part of them the first time."""
    from mujoco_playground._src import mjx_env

    mjx_env.ensure_menagerie_exists()
    return {"unitree_go1": Path(str(mjx_env.MENAGERIE_PATH)) / "unitree_go1",
            "xmls": Path(str(mjx_env.ROOT_PATH)) / "locomotion" / "go1" / "xmls"}


def _sweep():
    """The sweep's own push code. It imports its neighbours by the names they have in the sweep's repo."""
    copied = str(Path(__file__).resolve().parent / "copied")
    if copied not in sys.path:
        sys.path.insert(0, copied)
    from sweep import injected_env

    return injected_env


@functools.lru_cache(maxsize=1)
def environment():
    from mujoco_playground import registry

    return registry.load(ENVIRONMENT, config=registry.get_default_config(ENVIRONMENT))


def mass_and_gravity() -> tuple[float, float]:
    """The robot's mass in kg and gravity in m/s2, as its model has them."""
    model = environment().mj_model
    return float(model.body_subtreemass[_sweep().find_body_id(model)]), float(abs(model.opt.gravity[2]))


@functools.lru_cache(maxsize=1)
def _program():
    env, sweep = environment(), _sweep()
    trunk, floor = sweep.find_body_id(env.mj_model), sweep.find_floor_geom_id(env.mj_model)
    feet = jnp.asarray(env._feet_geom_id)
    base = env.mjx_model
    one_axis = jax.tree_util.tree_map(lambda _: None, base).replace(geom_friction=0)     # only the friction differs between rollouts

    def reset(model, key, asked):
        env._mjx_model = model
        state = sweep.init_push_info(env.reset(key))
        state.info["command"] = asked
        state.info["steps_until_next_cmd"] = jnp.asarray(NEVER, dtype=jnp.int32)
        return state

    def step(model, state, action, force_n, direction_rad, start_s):
        env._mjx_model = model
        return sweep.push_step(env, state, action, force_n, direction_rad, start_s, trunk)

    resets = jax.vmap(reset, in_axes=(one_axis, 0, 0))
    steps = jax.vmap(step, in_axes=(one_axis, 0, 0, 0, 0, 0))

    def program(policy, friction, force_n, direction_rad, start_s, asked, cut_step, acts, keys):
        rows = friction.shape[0]
        models = base.replace(geom_friction=jax.vmap(lambda mu: base.geom_friction.at[floor, 0].set(mu))(friction))
        begun = resets(models, keys, asked)

        def read_contacts(impl, met, used):
            """The lowest and highest friction met at a foot so far, by rollout, and how many contacts were read."""
            low, high, read = met
            listed = impl.nacon.reshape(-1)[0]
            pair, whose = impl.contact__geom, impl.contact__worldid
            at_foot = (((pair[:, 0] == floor) & jnp.isin(pair[:, 1], feet)) | ((pair[:, 1] == floor) & jnp.isin(pair[:, 0], feet)))
            whose = jnp.clip(whose, 0, rows - 1)
            mine = (jnp.arange(pair.shape[0]) < listed) & at_foot & used[whose]
            friction_met = impl.contact__friction[:, 0]
            low = low.at[whose].min(jnp.where(mine, friction_met, jnp.inf))
            high = high.at[whose].max(jnp.where(mine, friction_met, -jnp.inf))
            return (low, high, read.at[whose].add(mine.astype(jnp.int32))), listed

        def body(carry, k):
            state, met, was_finite = carry
            fed = state.obs["state"]
            action = jnp.where(acts[:, None], policy_net.act(policy, fed), 0.0)      # a held robot keeps its standing pose
            state = steps(models, state, action, jnp.where(k < cut_step, force_n, 0.0), direction_rad, start_s)
            data = state.data
            finite = jnp.all(jnp.isfinite(data.qpos), axis=1) & jnp.all(jnp.isfinite(data.qvel), axis=1)
            used = was_finite & finite                      # nothing is read from the step on at which a rollout broke down
            met, listed = read_contacts(data._impl, met, used)
            outside = data.xfrc_applied
            force = outside[:, trunk, :3]
            other = jnp.sum(jnp.abs(outside.at[:, trunk, :3].set(0.0)), axis=(1, 2))      # summed alone: a difference of two sums loses a small one
            return (state, met, used), {
                "position": data.qpos[:, :3], "quaternion": data.qpos[:, 3:7], "contacts": state.info["last_contact"],
                "fed": fed[:, -3:], "force": force, "other_force": other, "finite": finite, "listed": listed}

        met = (jnp.full(rows, jnp.inf), jnp.full(rows, -jnp.inf), jnp.zeros(rows, jnp.int32))
        (_, (low, high, read), _), out = jax.lax.scan(body, (begun, met, jnp.ones(rows, bool)), jnp.arange(STEPS))
        env._mjx_model = base                               # the environment is left as it was found
        return out, {"friction_low": low, "friction_high": high, "contacts_read": read,
                     "start_qpos": begun.data.qpos, "start_qvel": begun.data.qvel}

    return jax.jit(counted(program))


def run_batch(policy, inputs) -> dict:
    """One batch: the rollouts that `inputs` asks for, driven by `policy`, and all that is recorded of them.

    `policy` is the ten arrays of a policy file. `inputs` is what `rows.inputs` makes. Each array that has steps comes
    back with the rollout first and the step second."""
    given = {name: jnp.asarray(a) for name, a in inputs.items()}
    keys = jax.vmap(jax.random.PRNGKey)(given["seeds"])
    by_step, by_row = _program()(tuple(jnp.asarray(a, jnp.float32) for a in policy), given["friction"], given["force_n"],
                                 given["direction_rad"], given["start_s"], given["asked"], given["cut_step"], given["acts"], keys)
    most = int(np.asarray(by_step.pop("listed")).max())
    return {**{name: np.swapaxes(np.asarray(a), 0, 1) for name, a in by_step.items()},
            **{name: np.asarray(a) for name, a in by_row.items()}, "most_contacts": most}
