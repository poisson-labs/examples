"""A policy as a function of its ten arrays: 48 inputs in, 12 actions out, in 32-bit floats.

The arrays are an argument, so one compiled program serves every policy.
"""
from __future__ import annotations

import jax
import jax.numpy as jnp

ACTIONS = 12


def act(arrays, inputs):
    """The actions for inputs of 48 numbers, or for many of them along the first axis.

    The last layer gives 24 numbers. The first 12, through the hyperbolic tangent, are the actions; the others are only used in training."""
    mean, spread, *layers = (jnp.asarray(a, jnp.float32) for a in arrays)
    h = (jnp.asarray(inputs, jnp.float32) - mean) / spread
    last = len(layers) - 2
    for i in range(0, len(layers), 2):
        h = h @ layers[i] + layers[i + 1]
        if i < last:
            h = jax.nn.swish(h)
    return jnp.tanh(h[..., :ACTIONS])
