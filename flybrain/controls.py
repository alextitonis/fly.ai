"""Tested control wirings (shuffles) with matched no-stimulus blanks for FlyBrain.

Every control accepts either a loaded `FlyBrain` or a sparse weight matrix (rows =
postsynaptic, columns = presynaptic) and a seed, and returns `(W_ctrl, report)`:

    W_ctrl, report = degree_preserving(brain, seed=0)
    with use_wiring(brain, W_ctrl):
        base = blank_rates(brain, steps=50, seeds=[0, 1], warm=10)
        ...

All three controls enforce Dale's law (no neuron has mixed excitatory/inhibitory
outputs), keep `sensory_input=False` rows empty, and support per-row L1
input-strength matching (`match_input=True`, matching `flybrain.build`'s per-neuron
input normalization — enabled by default for `weight_shuffle` and `degree_preserving`).
"""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass
import warnings

import numpy as np
from scipy import sparse

from .brain import FlyBrain


@dataclass(frozen=True)
class ControlReport:
    """Summary of structural and input-strength properties of a control wiring."""
    kind: str
    seed: int
    nnz_before: int
    nnz_after: int
    self_loops: int
    mixed_sign_outputs: int
    input_sum_corr: float
    input_abs_corr: float
    in_degree_preserved: bool
    out_degree_preserved: bool
    sensory_rows_empty: bool
    match_input: bool

    def __post_init__(self):
        counts = (self.nnz_before,self.nnz_after,self.self_loops,self.mixed_sign_outputs)
        corrs = (self.input_sum_corr,self.input_abs_corr)
        flags = (self.in_degree_preserved,self.out_degree_preserved,self.sensory_rows_empty,self.match_input)
        if (not isinstance(self.kind,str) or not self.kind or isinstance(self.seed,bool)
                or not isinstance(self.seed,int) or self.seed < 0
                or any(isinstance(v,bool) or not isinstance(v,int) or v < 0 for v in counts)
                or any(isinstance(v,bool) or not isinstance(v,(int,float)) or v in (float("inf"),float("-inf"))
                       or (v == v and not -1 <= v <= 1) for v in corrs)
                or any(not isinstance(v,bool) for v in flags)):
            raise ValueError(f"malformed ControlReport: {self!r}")

    def __str__(self) -> str:
        return (
            f"{self.kind}(seed={self.seed}, match_input={self.match_input}): "
            f"nnz {self.nnz_before:,}->{self.nnz_after:,}, "
            f"self_loops={self.self_loops}, "
            f"mixed_sign_outputs={self.mixed_sign_outputs}, "
            f"input_sum_corr={self.input_sum_corr:.4f}, "
            f"input_abs_corr={self.input_abs_corr:.4f}, "
            f"in_deg={'yes' if self.in_degree_preserved else 'no'}, "
            f"out_deg={'yes' if self.out_degree_preserved else 'no'}, "
            f"sensory_empty={'yes' if self.sensory_rows_empty else 'no'}"
        )


def _canonical_csr(W: sparse.spmatrix) -> sparse.csr_matrix:
    M = sparse.csr_matrix(W, dtype=np.float32, copy=True)
    M.sum_duplicates()
    M.eliminate_zeros()
    M.sort_indices()
    return M


def _extract_matrix(
    brain_or_W: FlyBrain | sparse.spmatrix,
    sensory_mask: np.ndarray | None = None,
) -> tuple[sparse.csr_matrix, np.ndarray | None]:
    """Return `(W_csr, empty_row_mask)` from a `FlyBrain` or sparse weight matrix."""
    if isinstance(brain_or_W, FlyBrain):
        n = brain_or_W.n
        W_csc = sparse.csc_matrix(
            (brain_or_W.weights.copy(), brain_or_W.indices.copy(), brain_or_W.indptr.copy()),
            shape=(n, n),
            dtype=np.float32,
        )
        W = _canonical_csr(W_csc)
        if sensory_mask is None and not brain_or_W.sensory_input:
            if brain_or_W.superclass is None:
                raise RuntimeError("brain has no superclass metadata for sensory_input=False")
            sensory_mask = np.char.find(brain_or_W.superclass.astype(str), "sensory") >= 0
    elif sparse.issparse(brain_or_W):
        if brain_or_W.ndim != 2 or brain_or_W.shape[0] != brain_or_W.shape[1]:
            raise ValueError(f"weight matrix must be square, got {brain_or_W.shape}")
        W = _canonical_csr(brain_or_W)
    else:
        raise TypeError(f"expected FlyBrain or scipy.sparse matrix, got {type(brain_or_W).__name__}")

    if sensory_mask is not None:
        sensory_mask = np.asarray(sensory_mask, dtype=bool)
        if sensory_mask.shape != (W.shape[0],):
            raise ValueError(f"sensory_mask must have shape ({W.shape[0]},), got {sensory_mask.shape}")
        if sensory_mask.any():
            W = _canonical_csr(sparse.diags((~sensory_mask).astype(np.float32)) @ W)
    return W, sensory_mask


def _presynaptic_signs(W: sparse.csr_matrix, rng: np.random.Generator) -> np.ndarray:
    """Return +1/-1 sign per presynaptic neuron (column).

    Columns whose outgoing weights already share a single sign keep that sign;
    a mixed-sign column takes the sign of its column sum (`-1` if `< 0`, else `+1`).
    Columns with no outgoing edges sample a sign at the empirical positive fraction.
    """
    n = W.shape[0]
    W_csc = W.tocsc()
    col_sum = np.asarray(W_csc.sum(axis=0)).ravel()
    has_out = np.diff(W_csc.indptr) > 0
    pos_frac = float((col_sum[has_out] > 0).mean()) if has_out.any() else 0.5
    signs = np.where(rng.random(n) < pos_frac, np.float32(1.0), np.float32(-1.0))
    signs[has_out] = np.where(col_sum[has_out] < 0, np.float32(-1.0), np.float32(1.0))
    return signs


def _match_row_input_strength(W_orig: sparse.csr_matrix, W_ctrl: sparse.csr_matrix) -> sparse.csr_matrix:
    """Rescale each non-empty postsynaptic row of `W_ctrl` to match `W_orig`'s L1 input sum.

    Positive row scaling preserves every presynaptic neuron's sign, nnz, self-loop count,
    and in/out-degrees while restoring per-neuron input normalization (`build.py`).
    """
    n = W_orig.shape[0]
    target = np.asarray(np.abs(W_orig).sum(axis=1)).ravel().astype(np.float64)
    actual = np.asarray(np.abs(W_ctrl).sum(axis=1)).ravel().astype(np.float64)
    scale = np.ones(n, dtype=np.float32)
    nz = (actual > 0.0) & (target > 0.0)
    scale[nz] = (target[nz] / actual[nz]).astype(np.float32)
    # In erdos_renyi, a non-sensory row that was empty in W_orig may receive edges;
    # scale it to the median non-zero target (1.0 on MaleCNS) if any target exists.
    new_rows = (actual > 0.0) & (target == 0.0)
    if new_rows.any() and (target > 0.0).any():
        default_strength = float(np.median(target[target > 0.0]))
        scale[new_rows] = (default_strength / actual[new_rows]).astype(np.float32)
    return _canonical_csr(sparse.diags(scale) @ W_ctrl)


def _safe_corr(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if a.size < 2:
        return float("nan")
    sa = float(a.std())
    sb = float(b.std())
    if sa == 0.0 and sb == 0.0:
        return 1.0 if np.allclose(a, b) else 0.0
    if sa == 0.0 or sb == 0.0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def _mixed_sign_count(W: sparse.csr_matrix) -> int:
    W_csc = W.tocsc()
    pos = np.asarray((W_csc > 0).sum(axis=0)).ravel()
    neg = np.asarray((W_csc < 0).sum(axis=0)).ravel()
    return int(np.sum((pos > 0) & (neg > 0)))


def _build_report(
    kind: str,
    seed: int,
    W_orig: sparse.csr_matrix,
    W_ctrl: sparse.csr_matrix,
    sensory_mask: np.ndarray | None,
    match_input: bool,
) -> ControlReport:
    in_deg_orig = np.diff(W_orig.indptr)
    in_deg_ctrl = np.diff(W_ctrl.indptr)
    out_deg_orig = np.diff(W_orig.tocsc().indptr)
    out_deg_ctrl = np.diff(W_ctrl.tocsc().indptr)

    in_sum_orig = np.asarray(W_orig.sum(axis=1)).ravel()
    in_sum_ctrl = np.asarray(W_ctrl.sum(axis=1)).ravel()
    in_abs_orig = np.asarray(np.abs(W_orig).sum(axis=1)).ravel()
    in_abs_ctrl = np.asarray(np.abs(W_ctrl).sum(axis=1)).ravel()

    self_loops = int((W_ctrl.diagonal() != 0).sum())
    mixed_sign = _mixed_sign_count(W_ctrl)
    if sensory_mask is not None and sensory_mask.any():
        sensory_empty = bool(np.all(in_deg_ctrl[sensory_mask] == 0))
    else:
        sensory_empty = True

    return ControlReport(
        kind=kind,
        seed=int(seed),
        nnz_before=int(W_orig.nnz),
        nnz_after=int(W_ctrl.nnz),
        self_loops=self_loops,
        mixed_sign_outputs=mixed_sign,
        input_sum_corr=_safe_corr(in_sum_orig, in_sum_ctrl),
        input_abs_corr=_safe_corr(in_abs_orig, in_abs_ctrl),
        in_degree_preserved=bool(np.array_equal(in_deg_orig, in_deg_ctrl)),
        out_degree_preserved=bool(np.array_equal(out_deg_orig, out_deg_ctrl)),
        sensory_rows_empty=sensory_empty,
        match_input=bool(match_input),
    )


def _resolve_degree_preserving_conflicts(
    post: np.ndarray,
    pre: np.ndarray,
    n: int,
    rng: np.random.Generator,
    max_rounds: int = 64,
) -> tuple[np.ndarray, np.ndarray]:
    """Eliminate self-loops and duplicate `(post, pre)` pairs by swapping `post` entries.

    Swapping `post[i]` with `post[j]` preserves every neuron's exact in-degree and
    out-degree, never introduces edges into empty rows, and runs in O(nnz) time on
    large sparse graphs like MaleCNS (only the tiny conflicting subset is swapped).
    """
    m = len(post)
    if m == 0:
        return post, pre
    n64 = np.int64(n)
    for _outer in range(8):
        keys = post.astype(np.int64) * n64 + pre.astype(np.int64)
        order = np.argsort(keys, kind="mergesort")
        sorted_keys = keys[order]
        dup_mask = np.zeros(m, dtype=bool)
        if m > 1:
            dup_pos = np.flatnonzero(sorted_keys[1:] == sorted_keys[:-1]) + 1
            dup_mask[order[dup_pos]] = True
        bad = np.flatnonzero((post == pre) | dup_mask)
        if bad.size == 0:
            return post, pre

        added_keys: set[int] = set()
        for _ in range(max_rounds // 4):
            if bad.size == 0:
                return post, pre
            partners = rng.integers(0, m, size=bad.size)
            pi = post[bad]
            pj = post[partners]
            ci = pre[bad]
            cj = pre[partners]
            k1 = pj.astype(np.int64) * n64 + ci.astype(np.int64)
            k2 = pi.astype(np.int64) * n64 + cj.astype(np.int64)
            p1 = np.searchsorted(sorted_keys, k1)
            hit1 = (p1 < m) & (sorted_keys[np.minimum(p1, m - 1)] == k1)
            p2 = np.searchsorted(sorted_keys, k2)
            hit2 = (p2 < m) & (sorted_keys[np.minimum(p2, m - 1)] == k2)
            ok = (bad != partners) & (pi != pj) & (ci != cj) & (pj != ci) & (pi != cj) & (k1 != k2) & (~hit1) & (~hit2)
            still_bad = []
            used: set[int] = set()
            for idx_i, idx_j, valid, kk1, kk2, p_i, p_j in zip(
                bad.tolist(), partners.tolist(), ok.tolist(), k1.tolist(), k2.tolist(), pi.tolist(), pj.tolist()
            ):
                if (not valid) or (idx_i in used) or (idx_j in used) or (kk1 in added_keys) or (kk2 in added_keys):
                    still_bad.append(idx_i)
                    continue
                post[idx_i] = p_j
                post[idx_j] = p_i
                added_keys.add(kk1)
                added_keys.add(kk2)
                used.add(idx_i)
                used.add(idx_j)
            bad = np.array(still_bad, dtype=np.int64)

    # Deterministic fallback: random partner draws can repeatedly miss the few
    # partners that resolve a leftover conflict -- or, on a dense 10-neuron
    # block, stall on a duplicate no single partner can resolve at all --
    # leaving a duplicate pair that then merges and breaks degree preservation
    # even though a valid rewiring exists. Scan every partner for each remaining conflict instead of drawing
    # more random ones. A partner j resolves conflict i iff the swapped edges
    # (post[j], pre[i]) and (post[i], pre[j]) are not self-loops and do not
    # already exist, i.e. post[j] is absent from column pre[i] and pre[j] is
    # absent from row post[i]. Bounded to 64 leftover conflicts; each accepted
    # swap makes both edges clean, so the conflict count strictly drops. Seeds
    # the random loop already resolves return above and are unchanged.
    for _ in range(64):
        keys = post.astype(np.int64) * n64 + pre.astype(np.int64)
        order = np.argsort(keys, kind="mergesort")
        sorted_keys = keys[order]
        dup_mask = np.zeros(m, dtype=bool)
        if m > 1:
            dup_pos = np.flatnonzero(sorted_keys[1:] == sorted_keys[:-1]) + 1
            dup_mask[order[dup_pos]] = True
        bad = np.flatnonzero((post == pre) | dup_mask)
        if bad.size == 0 or bad.size > 64:
            break
        i = int(bad[0])
        pi, ci = int(post[i]), int(pre[i])
        ok = (
            ~np.isin(post, post[pre == ci])
            & ~np.isin(pre, pre[post == pi])
            & (post != ci)
            & (pre != pi)
        )
        ok[i] = False
        partners = np.flatnonzero(ok)
        if partners.size:
            j = int(partners[0])
            post[i], post[j] = post[j], post[i]
            continue
        # No two-edge swap resolves this conflict: every partner either recreates
        # an existing edge or a self-loop. Rotate `post` among three edges
        # instead -- (post[j], pre[i]), (post[k], pre[j]), (post[i], pre[k]) --
        # which preserves degrees the same way. With distinct pre and post
        # values across the three edges, the rotated edges are pairwise distinct
        # and cannot collide with the edges they replace; the column checks keep
        # them from colliding with any other edge.
        rotated = False
        j_candidates = np.flatnonzero(
            ~np.isin(post, post[pre == ci]) & (post != ci) & (pre != ci) & (post != pi)
        )
        for j in j_candidates[:32].tolist():
            pj, cj = int(post[j]), int(pre[j])
            k_ok = (
                ~np.isin(post, post[pre == cj])
                & ~np.isin(pre, pre[post == pi])
                & (post != cj)
                & (pre != pi)
                & (pre != ci)
                & (pre != cj)
                & (post != pi)
                & (post != pj)
            )
            k_ok[[i, j]] = False
            ks = np.flatnonzero(k_ok)
            if ks.size:
                k = int(ks[0])
                post[i], post[j], post[k] = post[j], post[k], post[i]
                rotated = True
                break
        if not rotated:
            break

    return post, pre


def weight_shuffle(
    brain_or_W: FlyBrain | sparse.spmatrix,
    seed: int = 0,
    *,
    match_input: bool = True,
    sensory_mask: np.ndarray | None = None,
) -> tuple[sparse.csr_matrix, ControlReport]:
    """Permute synapse weight magnitudes across the same `(post, pre)` pairs.

    Because edge pairs are kept verbatim, any self-loops already present in `W`
    are preserved (101 on MaleCNS with `sensory_input=True`). Each presynaptic
    column keeps its sign when all outgoing weights share one sign; a mixed-sign
    column takes the sign of its column sum. `match_input=True` (the default)
    rescales each postsynaptic row back to its original L1 input sum, matching
    `flybrain.build`'s per-cell normalization.
    """
    W_orig, s_mask = _extract_matrix(brain_or_W, sensory_mask)
    rng = np.random.default_rng(seed)
    coo = W_orig.tocoo()
    signs = _presynaptic_signs(W_orig, rng)
    perm_mag = rng.permutation(np.abs(coo.data))
    w_new = (perm_mag * signs[coo.col]).astype(np.float32, copy=False)
    W_ctrl = _canonical_csr(sparse.csr_matrix((w_new, (coo.row, coo.col)), shape=W_orig.shape, dtype=np.float32))
    if match_input:
        W_ctrl = _match_row_input_strength(W_orig, W_ctrl)
    return W_ctrl, _build_report("weight_shuffle", seed, W_orig, W_ctrl, s_mask, match_input)


def degree_preserving(
    brain_or_W: FlyBrain | sparse.spmatrix,
    seed: int = 0,
    *,
    match_input: bool = True,
    sensory_mask: np.ndarray | None = None,
) -> tuple[sparse.csr_matrix, ControlReport]:
    """Permute postsynaptic partners while keeping each synapse's presynaptic neuron
    and weight magnitude (preserving out-degree and in-degree), with no self-loops
    and duplicate pairs resolved by edge swaps. Each presynaptic neuron's outputs
    get one sign -- its existing sign, or the sign of its column sum for a
    mixed-sign column, as in `weight_shuffle` and `erdos_renyi` -- so the control
    enforces Dale's law even on a raw matrix whose columns do not already.

    `match_input=True` (the default) rescales each postsynaptic row back to its
    original L1 input sum, matching `flybrain.build`'s per-cell normalization.

    On dense or degenerate graphs where the bounded swap loop cannot eliminate every
    conflict, leftover self-loops are dropped and duplicate pairs are summed, a
    `RuntimeWarning` is emitted, and the resulting `nnz_after` and degree flags are
    recorded in the returned `ControlReport`.
    """
    W_orig, s_mask = _extract_matrix(brain_or_W, sensory_mask)
    rng = np.random.default_rng(seed)
    n = W_orig.shape[0]
    coo = W_orig.tocoo()
    pre = coo.col.astype(np.int32, copy=True)
    post = rng.permutation(coo.row.astype(np.int32, copy=False))
    data = coo.data.astype(np.float32, copy=True)
    # Dale's law, as in the other controls: one sign per presynaptic neuron, the
    # sign of its column sum for a mixed-sign column. Deterministic (no rng draw:
    # a column with no outgoing edges contributes no synapses here), so a wiring
    # whose columns already share one sign -- the connectome -- is unchanged,
    # seed for seed.
    col_sum = np.asarray(W_orig.sum(axis=0)).ravel()
    signs = np.where(col_sum < 0, np.float32(-1.0), np.float32(1.0))
    data = (np.abs(data) * signs[pre]).astype(np.float32, copy=False)

    post, pre = _resolve_degree_preserving_conflicts(post, pre, n, rng)
    # Guard against any mathematically unresolvable self-loop on a degenerate tiny graph.
    keep = post != pre
    dropped_self_loops = int((~keep).sum())
    if dropped_self_loops:
        post, pre, data = post[keep], pre[keep], data[keep]

    W_ctrl = _canonical_csr(sparse.csr_matrix((data, (post, pre)), shape=W_orig.shape, dtype=np.float32))
    if match_input:
        W_ctrl = _match_row_input_strength(W_orig, W_ctrl)
    report = _build_report("degree_preserving", seed, W_orig, W_ctrl, s_mask, match_input)
    if (
        dropped_self_loops
        or report.nnz_after != report.nnz_before
        or not report.in_degree_preserved
        or not report.out_degree_preserved
    ):
        merged_duplicates = max(0, (report.nnz_before - dropped_self_loops) - report.nnz_after)
        warnings.warn(
            f"degree_preserving(seed={seed}) could not resolve all conflicts within bounded swaps: "
            f"nnz {report.nnz_before:,}->{report.nnz_after:,} "
            f"(dropped_self_loops={dropped_self_loops}, merged_duplicates={merged_duplicates}, "
            f"in_deg={'yes' if report.in_degree_preserved else 'no'}, "
            f"out_deg={'yes' if report.out_degree_preserved else 'no'})",
            RuntimeWarning,
            stacklevel=2,
        )
    return W_ctrl, report


def erdos_renyi(
    brain_or_W: FlyBrain | sparse.spmatrix,
    seed: int = 0,
    *,
    match_input: bool = True,
    sensory_mask: np.ndarray | None = None,
) -> tuple[sparse.csr_matrix, ControlReport]:
    """Random `(post, pre)` pairs with the same neurons and edge count, no self-loops,
    no duplicate pairs, Dale's-law presynaptic signs, and `sensory_input=False` rows
    kept empty.

    Each presynaptic column keeps its sign when all outgoing weights share one sign;
    a mixed-sign column takes the sign of its column sum. `match_input=True` (the
    default, matching `weight_shuffle`, `degree_preserving`, and `flybrain.build`'s
    per-cell normalization) scales non-empty rows present in `W_orig` back to their
    original L1 input sum; rows that receive no edges stay empty (`0`), and
    previously empty non-sensory rows that receive edges are scaled to the median
    non-zero row L1 sum of `W_orig`. Pass `match_input=False` to keep the raw
    permuted weight magnitudes.
    """
    W_orig, s_mask = _extract_matrix(brain_or_W, sensory_mask)
    rng = np.random.default_rng(seed)
    n = W_orig.shape[0]
    m = int(W_orig.nnz)
    allowed_post = np.flatnonzero(~s_mask).astype(np.int32) if (s_mask is not None and s_mask.any()) else np.arange(n, dtype=np.int32)
    max_edges = int(len(allowed_post)) * max(n - 1, 0)
    if m > max_edges:
        raise ValueError(f"cannot sample {m} simple off-diagonal edges into {len(allowed_post)} allowed rows of size {n}")

    n64 = np.int64(n)
    keys = np.empty(0, dtype=np.int64)
    while keys.size < m:
        need = m - keys.size
        # Slight oversampling minimizes redraw iterations even on denser tiny fixtures.
        draw = max(need + max(need // 16, 16), need)
        p_cand = allowed_post[rng.integers(0, len(allowed_post), size=draw)]
        c_cand = rng.integers(0, n, size=draw, dtype=np.int32)
        ok = p_cand != c_cand
        cand_keys = p_cand[ok].astype(np.int64) * n64 + c_cand[ok].astype(np.int64)
        if keys.size == 0:
            keys = np.unique(cand_keys)
        else:
            keys = np.unique(np.concatenate([keys, cand_keys]))
        if keys.size > m:
            # Randomly drop excess unique draws rather than biasing toward low row indices.
            excess = keys.size - m
            drop = rng.choice(keys.size, size=excess, replace=False)
            keep = np.ones(keys.size, dtype=bool)
            keep[drop] = False
            keys = keys[keep]

    post = (keys // n64).astype(np.int32)
    pre = (keys % n64).astype(np.int32)
    signs = _presynaptic_signs(W_orig, rng)
    perm_mag = rng.permutation(np.abs(W_orig.data))
    w_new = (perm_mag * signs[pre]).astype(np.float32, copy=False)

    W_ctrl = _canonical_csr(sparse.csr_matrix((w_new, (post, pre)), shape=W_orig.shape, dtype=np.float32))
    if match_input:
        W_ctrl = _match_row_input_strength(W_orig, W_ctrl)
    return W_ctrl, _build_report("erdos_renyi", seed, W_orig, W_ctrl, s_mask, match_input)


@contextmanager
def use_wiring(brain: FlyBrain, W: sparse.spmatrix):
    """Temporarily replace `brain`'s synaptic weights with `W`, restoring the original
    wiring on exit (on CPU, deterministic CPU CSR, and CUDA)."""
    if not sparse.issparse(W) or W.shape != (brain.n, brain.n):
        raise ValueError(f"wiring must be a ({brain.n}, {brain.n}) sparse matrix, got {getattr(W, 'shape', type(W).__name__)}")
    W_csr = _canonical_csr(W)
    W_csc = W_csr.tocsc()

    old_indptr, old_indices, old_weights = brain.indptr, brain.indices, brain.weights
    has_det_csr = bool(getattr(brain, "deterministic", False))
    old_csr = (brain.csr_indptr, brain.csr_indices, brain.csr_weights) if has_det_csr else None
    has_gpu = brain.device == "cuda"
    old_gpu_W = getattr(brain, "_W", None) if has_gpu else None
    try:
        if has_gpu:
            from cupyx.scipy import sparse as cusparse
            brain._W = cusparse.csr_matrix(W_csr)
        if has_det_csr:
            brain.csr_indptr = np.ascontiguousarray(W_csr.indptr, np.int64)
            brain.csr_indices = np.ascontiguousarray(W_csr.indices, np.int64)
            brain.csr_weights = np.ascontiguousarray(W_csr.data, np.float32)
        brain.indptr, brain.indices, brain.weights = W_csc.indptr, W_csc.indices, W_csc.data
        yield brain
    finally:
        brain.indptr, brain.indices, brain.weights = old_indptr, old_indices, old_weights
        if has_det_csr and old_csr is not None:
            brain.csr_indptr, brain.csr_indices, brain.csr_weights = old_csr
        if has_gpu:
            brain._W = old_gpu_W


def blank_rates(
    brain: FlyBrain,
    steps: int,
    seeds: Iterable[int],
    *,
    warm: int = 0,
) -> np.ndarray:
    """Run matched no-stimulus trials on `brain` for each seed and return firing rates
    in Hz with shape `(brain.n, len(seeds) * brain.batch)`."""
    if (isinstance(steps,bool) or not isinstance(steps,int) or steps <= 0
            or isinstance(warm,bool) or not isinstance(warm,int) or warm < 0
            or isinstance(seeds,(str,bytes)) or not seeds
            or any(isinstance(s,bool) or not isinstance(s,int) or s < 0 for s in seeds)
            or isinstance(getattr(brain,"dt",None),bool) or not isinstance(getattr(brain,"dt",None),(int,float))
            or not 0 < brain.dt < float("inf") or isinstance(getattr(brain,"batch",None),bool)
            or not isinstance(getattr(brain,"batch",None),int) or brain.batch <= 0
            or isinstance(getattr(brain,"n",None),bool) or not isinstance(getattr(brain,"n",None),int) or brain.n <= 0):
        raise ValueError(f"blank_rates needs a brain and positive int steps, non-negative int warm and seeds, not {steps!r}, {warm!r}, {seeds!r}")
    seed_list = list(seeds)

    batch = brain.batch
    window = steps * brain.dt
    runs = []
    for seed in seed_list:
        brain.reset(seed)
        for _ in range(warm):
            brain.step()
        counts = np.zeros((brain.n, batch), dtype=np.int32)
        for _ in range(steps):
            fired = brain.step()
            if batch == 1:
                counts[fired, 0] += 1
            else:
                for k, f in enumerate(fired):
                    counts[f, k] += 1
        runs.append(counts / window)
    return np.concatenate(runs, axis=1)
