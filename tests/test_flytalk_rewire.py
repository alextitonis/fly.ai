"""Regression tests for flytalk.rewire input-strength preservation and --fix-sensory active edges."""
from __future__ import annotations

import numpy as np
from scipy import sparse

from flybrain import FlyBrain
from flytalk import rewire


def _row_abs_sums(brain: FlyBrain) -> np.ndarray:
    W = sparse.csc_matrix((brain.weights, brain.indices, brain.indptr), shape=(brain.n, brain.n)).tocsr()
    return np.asarray(np.abs(W).sum(axis=1)).ravel()


def test_rewire_preserves_postsynaptic_input_normalization(tmp_path):
    """In a build.py-normalized connectome (every driven neuron's incoming |w| sums to 1),
    moving edges between low- and high-in-degree neurons must rescale each postsynaptic row
    back to its pre-rewire L1 input strength instead of inflating/silencing neuron gains."""
    n = 24
    post, pre, w = [], [], []
    for src in (5, 6):
        post.append(0)
        pre.append(src)
        w.append(0.5)
    for dst in (1, 2, 3, 4):
        for k, src in enumerate(range(7, 17)):
            post.append(dst)
            pre.append(src)
            w.append(0.1 if k % 2 == 0 else -0.1)

    W = sparse.csr_matrix((np.array(w, np.float32), (post, pre)), shape=(n, n))
    sparse.save_npz(tmp_path / "weights.npz", W, compressed=False)
    np.savez(
        tmp_path / "brain.npz",
        ids=np.arange(n, dtype=np.int64),
        visual=np.array([20], dtype=np.int32),
        azimuth=np.array([0.5], dtype=np.float32),
        cell_type=np.array(["n"] * n, dtype="<U8"),
        side=np.array(["L"] * n, dtype="<U2"),
        superclass=np.array(["cb_intrinsic"] * n, dtype="<U16"),
    )

    brain = FlyBrain(data=tmp_path, device="cpu", deterministic=True)
    before_sums = _row_abs_sums(brain)
    before_in_deg = np.bincount(brain.indices[brain.weights != 0], minlength=n)
    np.testing.assert_allclose(before_sums[:5], np.ones(5), atol=1e-6)

    rewire(brain, seed=3)

    after_sums = _row_abs_sums(brain)
    after_in_deg = np.bincount(brain.indices[brain.weights != 0], minlength=n)
    assert np.array_equal(after_in_deg, before_in_deg)
    np.testing.assert_allclose(after_sums, before_sums, rtol=1e-6, atol=1e-6)
    fired = np.arange(n, dtype=np.int64)
    default = FlyBrain(data=tmp_path, device="cpu", deterministic=False)
    rewire(default, seed=3)
    np.testing.assert_allclose(brain.synaptic_input(fired), default.synaptic_input(fired), atol=1e-6)


def test_rewire_with_sensory_input_disabled_keeps_active_edge_count_and_degrees(make_brain):
    """FlyBrain(sensory_input=False) zeroes sensory-target weights in place without
    dropping their CSC slots. Permuting all `brain.indices` mixed those zero-weight slots
    onto non-sensory targets and zeroed new sensory hits a second time, losing active synapses."""
    brain = make_brain(noise=False, sensory_input=False, deterministic=True)
    sensory = np.char.find(brain.superclass.astype(str), "sensory") >= 0

    before_nnz = int(np.count_nonzero(brain.weights))
    before_in_deg = np.bincount(brain.indices[brain.weights != 0], minlength=brain.n)
    before_sums = _row_abs_sums(brain)

    rewire(brain, seed=3)

    after_nnz = int(np.count_nonzero(brain.weights))
    after_in_deg = np.bincount(brain.indices[brain.weights != 0], minlength=brain.n)
    after_sums = _row_abs_sums(brain)

    assert after_nnz == before_nnz
    assert np.all(after_in_deg[sensory] == 0)
    assert np.array_equal(after_in_deg, before_in_deg)
    np.testing.assert_allclose(after_sums, before_sums, rtol=1e-6, atol=1e-6)
