from pathlib import Path
import sys

import numpy as np

NOTEBOOKS_DIR = Path(__file__).resolve().parents[1] / "notebooks"
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from looming_escape.scramble import apply_scramble, scramble_csc


def test_scramble_preserves_postsynaptic_abs_weight_totals_without_bad_pairs():
    # Five source columns with a sparse directed cycle and mixed edge signs.
    indptr = np.array([0, 2, 4, 6, 8, 10])
    indices = np.array([1, 2, 2, 3, 3, 4, 4, 0, 0, 1])
    weights = np.array([1., -2., 4., -5., 7., -8., 10., -11., 13., -14.])
    sources = np.repeat(np.arange(5), np.diff(indptr))
    before = np.bincount(indices, weights=np.abs(weights), minlength=5)

    _, repaired_targets, repaired_weights, _ = scramble_csc(
        indptr, indices, weights, seed=7
    )

    after = np.bincount(repaired_targets, weights=np.abs(repaired_weights), minlength=5)
    pairs = np.column_stack((sources, repaired_targets))
    assert np.allclose(after, before, rtol=1e-12, atol=1e-12)
    assert not np.any(sources == repaired_targets)
    assert len(np.unique(pairs, axis=0)) == len(pairs)
    assert np.array_equal(np.sign(repaired_weights), np.sign(weights))


def test_apply_scramble_reaches_a_deterministic_brain(make_brain):
    """apply_scramble replaces the CSC wiring; the deterministic path sums from
    a CSR snapshot taken at construction, so without a refresh the scrambled
    control silently stays the real connectome."""
    from conftest import A

    fired = np.array([A], dtype=np.int64)
    det = make_brain(deterministic=True)
    before = det.synaptic_input(fired).copy()
    apply_scramble(det, seed=7)
    after = det.synaptic_input(fired)
    assert not np.array_equal(before, after), "scramble did not change the deterministic input"

    default = make_brain()
    apply_scramble(default, seed=7)
    np.testing.assert_allclose(after, default.synaptic_input(fired), atol=1e-6)


def test_apply_scramble_reaches_a_cuda_brain(make_brain, monkeypatch):
    """A CUDA brain sums from the _W snapshot uploaded at construction, not the
    CSC arrays apply_scramble replaces -- refresh_csr must rebuild that too,
    or the scrambled control silently stays the real connectome on GPU."""
    import types

    captured = {}

    def fake_csr_matrix(W):
        captured["W"] = W
        return ("cuda-csr", W)

    sparse_mod = types.SimpleNamespace(csr_matrix=fake_csr_matrix)
    scipy_mod = types.SimpleNamespace(sparse=sparse_mod)
    cupyx_mod = types.SimpleNamespace(scipy=scipy_mod)
    monkeypatch.setitem(sys.modules, "cupyx", cupyx_mod)
    monkeypatch.setitem(sys.modules, "cupyx.scipy", scipy_mod)
    monkeypatch.setitem(sys.modules, "cupyx.scipy.sparse", sparse_mod)

    brain = make_brain()
    brain.device = "cuda"
    brain._W = ("cuda-csr", "construction-time wiring")
    apply_scramble(brain, seed=7)
    assert brain._W[1] is captured["W"]
    from scipy import sparse as sp
    expected = sp.csc_matrix((brain.weights, brain.indices, brain.indptr),
                             shape=(brain.n, brain.n)).tocsr()
    np.testing.assert_array_equal(captured["W"].toarray(), expected.toarray())
