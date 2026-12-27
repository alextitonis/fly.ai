"""use_weights in scripts/bench_reservoir.py must refresh deterministic CSR and CUDA _W snapshots."""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import numpy as np
from scipy import sparse

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bench_reservoir.py"
_spec = importlib.util.spec_from_file_location("bench_reservoir_uw", _SCRIPT)
bench = importlib.util.module_from_spec(_spec)
sys.modules["bench_reservoir_uw"] = bench
_spec.loader.exec_module(bench)


def test_use_weights_reaches_a_deterministic_brain(make_brain):
    """A deterministic FlyBrain sums synaptic input from csr_indptr/csr_indices/csr_weights
    snapshotted at construction; swapping CSC arrays in use_weights without refresh_csr
    leaves control rollouts running the original connectome."""
    from conftest import A, B

    det = make_brain(noise=False, deterministic=True)
    default = make_brain(noise=False, deterministic=False)
    fired = np.array([A], dtype=np.int64)
    assert det.synaptic_input(fired)[B, 0] == np.float32(0.5)

    # Swap to a wiring where A inhibits B (-0.75) instead of exciting B (+0.5).
    W_alt = sparse.csr_matrix(([-0.75], ([B], [A])), shape=(det.n, det.n), dtype=np.float32)
    bench.use_weights(det, W_alt)
    bench.use_weights(default, W_alt)

    np.testing.assert_allclose(det.synaptic_input(fired), default.synaptic_input(fired), atol=1e-6)
    assert det.synaptic_input(fired)[B, 0] == np.float32(-0.75)


def test_use_weights_reaches_a_cuda_brain(make_brain, monkeypatch):
    """A CUDA FlyBrain multiplies against brain._W uploaded at construction; use_weights
    must rebuild _W via refresh_csr when swapping to a control wiring."""
    from conftest import A, B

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

    brain = make_brain(noise=False)
    brain.device = "cuda"
    brain._W = ("cuda-csr", "construction-time wiring")

    W_alt = sparse.csr_matrix(([-0.75], ([B], [A])), shape=(brain.n, brain.n), dtype=np.float32)
    bench.use_weights(brain, W_alt)

    assert "W" in captured and brain._W[1] is captured["W"]
    np.testing.assert_array_equal(captured["W"].toarray(), W_alt.toarray())
