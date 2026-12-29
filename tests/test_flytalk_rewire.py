"""flytalk.rewire is the degree-preserving control: no self-loops, no doubled edges.

A plain permutation of the postsynaptic targets lands synapses back on their own
presynaptic neuron and stacks two synapses from one neuron onto the same target,
so the rewired control gained self-loops and double-weight edges the connectome
does not have -- on this fixture 14 of 20 seeds made a self-loop, and seed 9 a
duplicate pair. The scramble must keep every neuron's in- and out-degree and
each synapse's weight while making neither.
"""
from __future__ import annotations

import numpy as np


def test_rewire_makes_no_self_loops_or_duplicate_edges(make_brain):
    from flytalk import rewire

    for seed in range(20):
        brain = make_brain()
        in_degree = np.bincount(brain.indices, minlength=brain.n)
        out_degree = np.diff(brain.indptr).copy()
        weights = np.sort(brain.weights.copy())

        rewire(brain, seed=seed)

        pre = np.repeat(np.arange(brain.n), np.diff(brain.indptr))
        post = brain.indices
        assert not np.any(post == pre), f"seed {seed}: rewired control has a self-loop"
        assert len(set(zip(post.tolist(), pre.tolist()))) == len(post), \
            f"seed {seed}: rewired control stacks two synapses on one target"
        assert np.array_equal(np.bincount(post, minlength=brain.n), in_degree)
        assert np.array_equal(np.diff(brain.indptr), out_degree)
        assert np.array_equal(np.sort(brain.weights), weights)
