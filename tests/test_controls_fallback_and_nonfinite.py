"""Deterministic fallback resolves remaining conflicts past an unresolvable bad[0]; controls reject non-finite weights."""
import numpy as np
import pytest
from scipy import sparse

from flybrain.controls import (
    _resolve_degree_preserving_conflicts,
    degree_preserving,
    erdos_renyi,
    weight_shuffle,
)


class _ZeroPartnerRng:
    def integers(self, low, high, size):
        return np.zeros(size, dtype=np.int64)


def test_fallback_resolves_later_conflicts_when_first_conflict_is_unresolvable():
    # Pre-neuron 0 connects to all 4 posts (0, 1, 2, 3), so its (0, 0) self-loop cannot
    # be swapped away; self-loops (1, 1) and (2, 2) at bad[1:] CAN swap to (2, 1) and (1, 2).
    post = np.array([0, 1, 2, 3, 1, 2], dtype=np.int32)
    pre = np.array([0, 0, 0, 0, 1, 2], dtype=np.int32)
    out_post, out_pre = _resolve_degree_preserving_conflicts(post.copy(), pre.copy(), 4, _ZeroPartnerRng())
    assert int((out_post == out_pre).sum()) == 1
    assert set(zip(out_post.tolist(), out_pre.tolist())) == {(0, 0), (1, 0), (2, 0), (3, 0), (2, 1), (1, 2)}


@pytest.mark.parametrize("fn", [weight_shuffle, degree_preserving, erdos_renyi])
@pytest.mark.parametrize("bad_val", [np.nan, np.inf, -np.inf])
def test_controls_reject_non_finite_weights(fn, bad_val):
    W = sparse.csr_matrix(([bad_val, 0.5], ([0, 1], [1, 0])), shape=(3, 3), dtype=np.float32)
    with pytest.raises(ValueError, match="non-finite"):
        fn(W, seed=0)
