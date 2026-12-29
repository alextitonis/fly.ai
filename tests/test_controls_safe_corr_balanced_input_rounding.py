"""Regression test for ControlReport.input_sum_corr on E/I-balanced float32 wirings."""
import numpy as np
from scipy import sparse

from flybrain.controls import _build_report, weight_shuffle


def _balanced_ei_matrix(n: int = 30, seed: int = 4) -> sparse.csr_matrix:
    """Normalized Dale's-law graph where every row has +0.5 excitatory and -0.5 inhibitory input."""
    rng = np.random.default_rng(seed)
    rows, cols, vals = [], [], []
    for i in range(n):
        exc_pre = rng.choice([j for j in range(n // 2) if j != i], size=3, replace=False)
        inh_pre = rng.choice([j for j in range(n // 2, n) if j != i], size=3, replace=False)
        ew = rng.dirichlet([1.0, 1.0, 1.0]).astype(np.float32) * np.float32(0.5)
        iw = -rng.dirichlet([1.0, 1.0, 1.0]).astype(np.float32) * np.float32(0.5)
        for j, w in zip(exc_pre, ew):
            rows.append(i)
            cols.append(j)
            vals.append(w)
        for j, w in zip(inh_pre, iw):
            rows.append(i)
            cols.append(j)
            vals.append(w)
    return sparse.csr_matrix((np.array(vals, dtype=np.float32), (rows, cols)), shape=(n, n))


def test_input_sum_corr_ignores_float32_cancellation_noise_on_balanced_ei_rows():
    W_bal = _balanced_ei_matrix()
    # Reorder each row's excitatory magnitudes so every row keeps exact L1=1.0 and true net sum=0.0,
    # changing only ~1e-8 float32 summation residuals.
    W_bal2 = W_bal.copy()
    for i in range(W_bal2.indptr.size - 1):
        sl = slice(W_bal2.indptr[i], W_bal2.indptr[i + 1])
        pos = W_bal2.data[sl] > 0
        W_bal2.data[sl][pos] = W_bal2.data[sl][pos][::-1]

    rep_same = _build_report("balanced_check", 0, W_bal, W_bal2, None, True)
    assert rep_same.input_abs_corr == 1.0
    assert rep_same.input_sum_corr == 1.0

    # Shuffling magnitudes across excitatory/inhibitory columns breaks E/I balance on W_ctrl,
    # while W_orig's net row sum is constant 0 -> correlation with a constant vector must be 0.0,
    # not random correlation with W_orig's ~1e-8 float32 cancellation noise.
    _, rep_ws = weight_shuffle(W_bal, seed=0)
    assert rep_ws.input_abs_corr == 1.0
    assert rep_ws.input_sum_corr == 0.0
