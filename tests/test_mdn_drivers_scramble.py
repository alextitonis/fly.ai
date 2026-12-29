"""Regression tests for notebooks.mdn_drivers.analysis.scramble_csc."""
import numpy as np
from scipy import sparse

from notebooks.mdn_drivers.analysis import scramble_csc


def test_mdn_drivers_scramble_preserves_nnz_and_degrees():
    rng = np.random.default_rng(7)
    n = 30
    signs = np.where(rng.random(n) < 0.7, 1.0, -1.0)
    dense = (rng.random((n, n)) < 0.35).astype(np.float32) * rng.uniform(0.1, 1.0, (n, n)).astype(np.float32)
    np.fill_diagonal(dense, 0.0)
    dense *= signs[None, :]
    row_abs = np.abs(dense).sum(axis=1, keepdims=True)
    dense = np.divide(dense, row_abs, out=np.zeros_like(dense), where=row_abs > 0)
    W = sparse.csr_matrix(dense)
    W_scr = scramble_csc(W, seed=20261205)
    assert W_scr.nnz == W.nnz
    assert W_scr.scramble_removed_pairs == 0
    assert np.array_equal(np.diff(W_scr.indptr), np.diff(W.indptr))
    assert np.array_equal(np.diff(W_scr.tocsc().indptr), np.diff(W.tocsc().indptr))
