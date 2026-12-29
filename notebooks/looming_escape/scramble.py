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
            swapped = False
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
                swapped = True
                swapped_total += 2
                break
            if not swapped:
                for e2 in same_sign[rng.permutation(len(same_sign))].tolist():
                    e2 = int(e2)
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
                else:
                    # 3-edge same-sign target rotation when every 2-edge swap collides
                    perm_ss = same_sign[rng.permutation(len(same_sign))].tolist()
                    for e2 in perm_ss[:64]:
                        e2 = int(e2)
                        v, b = int(sources[e2]), int(targets[e2])
                        if e2 == e1 or u == b or has_pair(u, b, (int(e1), e2)):
                            continue
                        for e3 in perm_ss[:64]:
                            e3 = int(e3)
                            w_src, c_tgt = int(sources[e3]), int(targets[e3])
                            if e3 in (e1, e2) or v == c_tgt or w_src == a or b == c_tgt:
                                continue
                            excl = (int(e1), e2, e3)
                            if has_pair(v, c_tgt, excl) or has_pair(w_src, a, excl):
                                continue
                            targets[e1], targets[e2], targets[e3] = b, c_tgt, a
                            repaired = True
                            swapped_total += 3
                            break
                        if repaired:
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

    for col in range(n):
        lo, hi = int(indptr_out[col]), int(indptr_out[col + 1])
        if hi - lo > 1:
            col_order = np.argsort(targets[lo:hi], kind="mergesort")
            targets[lo:hi] = targets[lo:hi][col_order]
            weights_out[lo:hi] = weights_out[lo:hi][col_order]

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
