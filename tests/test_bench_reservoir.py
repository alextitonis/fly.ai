"""The reservoir benchmark's controls keep Dale's law: no neuron gets both excitatory and
inhibitory outputs, and a presynaptic neuron keeps the connectome's sign for it."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
from scipy import sparse

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bench_reservoir.py"
_spec = importlib.util.spec_from_file_location("bench_reservoir", _SCRIPT)
bench = importlib.util.module_from_spec(_spec)
sys.modules["bench_reservoir"] = bench
_spec.loader.exec_module(bench)


def _column_signs(W):
    csc = W.tocsc()
    signs = np.zeros(W.shape[1], dtype=int)
    for j in range(W.shape[1]):
        data = csc.data[csc.indptr[j]:csc.indptr[j + 1]]
        if len(data):
            signs[j] = 1 if (data > 0).all() else -1 if (data < 0).all() else 9
    return signs


def _connectome(n=40):
    rng = np.random.default_rng(0)
    signs = rng.choice([-1.0, 1.0], size=n)
    coo = sparse.random(n, n, density=0.3, random_state=1, dtype=np.float32).tocoo()
    return sparse.csr_matrix(
        (np.abs(coo.data) * signs[coo.col], (coo.row, coo.col)), shape=(n, n), dtype=np.float32)


def test_controls_keep_presynaptic_signs():
    original = _connectome()
    want = _column_signs(original)
    assert bench.mixed_sign_columns(original) == 0
    for seed in range(5):
        wirings = bench.control_wirings(original, seed)
        bench.check_wiring(wirings)
        for net in ("weight-shuffle", "rewired", "erdos-renyi"):
            assert wirings[net].nnz == original.nnz
            assert bench.mixed_sign_columns(wirings[net]) == 0
            got = _column_signs(wirings[net])
            # Every neuron that sends in both keeps the connectome's sign for it.
            both = (want != 0) & (got != 0)
            assert np.array_equal(got[both], want[both])
