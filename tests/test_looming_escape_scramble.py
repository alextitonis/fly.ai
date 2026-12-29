"""Regression tests for notebooks.looming_escape.scramble."""
import numpy as np
from scipy import sparse

from notebooks.looming_escape.scramble import scramble_csc


def test_scramble_csc_sorts_csc_columns_and_resolves_3cycle_and_sparse_conflicts():
    # Dense 4-neuron excitatory + 2-neuron inhibitory Dale's-law graph where 2-edge swaps
    # alone can deadlock in a 3-cycle and unsorted targets break canonical CSC format.
    M = sparse.csc_matrix(
        (
            np.array([0.4, 0.6, 0.3, 0.7, 0.5, 0.5, -0.4, -0.6, -0.5, -0.5], np.float32),
            ([1, 3, 0, 2, 0, 1, 2, 5, 0, 4], [0, 0, 1, 1, 2, 2, 4, 4, 5, 5]),
        ),
        shape=(6, 6),
    )
    for seed in range(25):
        ip, idx, w, _ = scramble_csc(M.indptr, M.indices, M.data, seed=seed)
        rebuilt = sparse.csc_matrix((w, idx, ip), shape=(6, 6))
        assert rebuilt.has_canonical_format
        for col in range(6):
            lo, hi = ip[col], ip[col + 1]
            if hi - lo > 1:
                assert np.all(np.diff(idx[lo:hi]) > 0)
