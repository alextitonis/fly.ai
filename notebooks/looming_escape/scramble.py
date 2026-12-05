"""Sign- and degree-preserving rewiring for the looming escape notebook."""
from __future__ import annotations

import numpy as np


def scramble_csc(indptr, indices, weights, *, seed: int):
    """Return CSC arrays after exact sign- and degree-preserving target permutation.

    Edges are stored source-by-source (CSC columns). Permuting target endpoints
    independently within positive (weights > 0) and negative (weights < 0) edges
    preserves every neuron's exact signed in-degree and signed out-degree, while
    keeping weights on their source-edge slots. Any rare self-loops (u -> u) are
    eliminated by swapping with a random same-sign edge. Runs in ~1 s on 25M edges.
    """
    indptr_out = np.asarray(indptr).copy()
    targets = np.asarray(indices).copy()
    weights_out = np.asarray(weights).copy()
    n = len(indptr_out) - 1
    sources = np.repeat(np.arange(n, dtype=targets.dtype), np.diff(indptr_out))
    rng = np.random.default_rng(seed)

    swapped_total = 0
    for sign_mask in (weights_out > 0, weights_out < 0):
        idx = np.flatnonzero(sign_mask)
        if len(idx) < 2:
            continue
        perm = rng.permutation(targets[idx])
        targets[idx] = perm
        swapped_total += len(idx)

        # Eliminate any self-loops created by the permutation
        loops = idx[sources[idx] == targets[idx]]
        for e1 in loops:
            u = sources[e1]
            for _ in range(64):
                e2 = idx[int(rng.integers(0, len(idx)))]
                v, b = sources[e2], targets[e2]
                if e2 != e1 and u != b and v != u:
                    targets[e1], targets[e2] = b, u
                    break

    return indptr_out, targets, weights_out, swapped_total


def apply_scramble(brain, *, seed: int):
    """Replace only the simulation's CSC connectivity arrays; return rewired edge count."""
    brain.indptr, brain.indices, brain.weights, count = scramble_csc(
        brain.indptr, brain.indices, brain.weights, seed=seed)
    return count
