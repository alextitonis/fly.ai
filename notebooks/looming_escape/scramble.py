"""Sign- and degree-preserving rewiring for the looming escape notebook."""
from __future__ import annotations

import numpy as np


def scramble_csc(indptr, indices, weights, *, seed: int):
    """Return CSC arrays after sign-preserving, simple-graph target rewiring.

    Edges are stored source-by-source (CSC columns). Target endpoints are shuffled
    within each weight sign, then same-sign double-edge swaps remove self-loops
    and repeated source/target pairs. Finally, each target's incoming absolute
    weight total is restored to its original value by row-wise rescaling.
    """
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError(f"seed must be a non-negative int, not {seed!r}")
    _ip, _ix, _w = np.asarray(indptr), np.asarray(indices), np.asarray(weights)
    if (_ip.ndim != 1 or len(_ip) < 2 or not np.issubdtype(_ip.dtype, np.integer) or _ip[0] != 0
            or np.any(np.diff(_ip) < 0) or _ix.ndim != 1 or not np.issubdtype(_ix.dtype, np.integer)
            or len(_ix) != _ip[-1] or np.any(_ix < 0) or np.any(_ix >= len(_ip) - 1)
            or _w.ndim != 1 or len(_w) != len(_ix) or not np.issubdtype(_w.dtype, np.number)
            or not np.all(np.isfinite(_w)) or np.any(_w == 0)):
        raise ValueError("malformed CSC: indptr must start at 0 and not decrease, indices in range, weights finite non-zero")
    indptr_out = np.asarray(indptr).copy()
    targets = np.asarray(indices).copy()
    weights_out = np.asarray(weights).copy()
    n = len(indptr_out) - 1
    sources = np.repeat(np.arange(n, dtype=targets.dtype), np.diff(indptr_out))
    rng = np.random.default_rng(seed)
    original_abs_in = np.bincount(targets, weights=np.abs(weights_out), minlength=n)
    sign_edges = (np.flatnonzero(weights_out > 0), np.flatnonzero(weights_out < 0))

    swapped_total = 0
    for sign_mask in (weights_out > 0, weights_out < 0):
        idx = np.flatnonzero(sign_mask)
        if len(idx) < 2:
            continue
        perm = rng.permutation(targets[idx])
        targets[idx] = perm
        swapped_total += len(idx)

    def has_pair(source, target, excluded):
        lo, hi = indptr_out[source:source + 2]
        edge_ids = np.arange(lo, hi)
        hit = targets[lo:hi] == target
        for edge in excluded:
            hit &= edge_ids != edge
        return bool(np.any(hit))

    # Repair loops and duplicate pairs with degree-preserving same-sign swaps.
    # Recompute the conflict list each pass because each swap can resolve more
    # than one collision. Sparse connectome rows normally need only a few passes.
    for _ in range(32):
        loop_edges = np.flatnonzero(sources == targets)
        pair_ids = sources.astype(np.int64) * n + targets
        order = np.argsort(pair_ids, kind="stable")
        repeated = order[1:][pair_ids[order[1:]] == pair_ids[order[:-1]]]
        conflicts = np.unique(np.concatenate((loop_edges, repeated)))
        if len(conflicts) == 0:
            break

        repaired = False
        for e1 in conflicts:
            u, a = int(sources[e1]), int(targets[e1])
            if u != a and not has_pair(u, a, (int(e1),)):  # a prior swap may have fixed it
                continue
            same_sign = sign_edges[0 if weights_out[e1] > 0 else 1]
            for _ in range(256):
                e2 = int(same_sign[int(rng.integers(0, len(same_sign)))])
                if e1 == e2:
                    continue
                v, b = int(sources[e2]), int(targets[e2])
                if u == b or v == a:
                    continue
                excluded = (int(e1), e2)
                if has_pair(u, b, excluded) or has_pair(v, a, excluded):
                    continue
                targets[e1], targets[e2] = b, a
                repaired = True
                swapped_total += 2
                break
        if not repaired:
            raise RuntimeError("could not repair self-loops/duplicate pairs in scrambled wiring")
    else:
        raise RuntimeError("scrambled wiring repair exceeded 32 passes")

    # Restore the original incoming absolute-weight normalization per target.
    scrambled_abs_in = np.bincount(targets, weights=np.abs(weights_out), minlength=n)
    active = scrambled_abs_in > 0
    scale = np.ones(n, dtype=weights_out.dtype)
    scale[active] = original_abs_in[active] / scrambled_abs_in[active]
    weights_out *= scale[targets]

    assert not np.any(sources == targets), "scrambled wiring contains self-loops"
    pair_ids = sources.astype(np.int64) * n + targets
    assert len(np.unique(pair_ids)) == len(pair_ids), "scrambled wiring contains duplicate pairs"
    repaired_abs_in = np.bincount(targets, weights=np.abs(weights_out), minlength=n)
    assert np.allclose(repaired_abs_in, original_abs_in, rtol=1e-6, atol=1e-8)

    return indptr_out, targets, weights_out, swapped_total


def apply_scramble(brain, *, seed: int):
    """Replace only the simulation's CSC connectivity arrays; return rewired edge count."""
    brain.indptr, brain.indices, brain.weights, count = scramble_csc(
        brain.indptr, brain.indices, brain.weights, seed=seed)
    # A deterministic brain sums from a CSR snapshot taken at construction, so
    # without this the scrambled control silently stays the real connectome
    # (the same refresh flytalk.rewire does). No-op on the default path.
    brain.refresh_csr()
    return count
