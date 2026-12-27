"""robustness_sims.apl must refresh deterministic and CUDA wiring snapshots when scaling APL weights."""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from conftest import A, B, INH, SENS

_MOD_PATH = Path(__file__).resolve().parents[1] / "notebooks" / "robustness" / "robustness_sims.py"
_spec = importlib.util.spec_from_file_location("robustness_sims", _MOD_PATH)
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)


def _apl_spec():
    # A excites B (+0.5) and INH inhibits B (-0.6 in conftest, scaled by apl_gain).
    # At apl_gain=0.0, INH's inhibition is zeroed so odor [A, INH] fires B on every step;
    # at unscaled apl_gain=1.0, INH cancels A and B never fires.
    return {
        "dt": 0.020,
        "apl": {
            "kc": np.array([B], dtype=np.int64),
            "apl": np.array([INH], dtype=np.int64),
            "apl_gain": 0.0,
            "seeds": [0],
            "T": 6,
            "on": (0, 4),
            "tail": 2,
            "odors": {"odor1": np.array([A, INH], dtype=np.int64)},
            "null": np.array([SENS], dtype=np.int64),
            "strength": 1.5,
            "resp": 1,
        },
    }


def test_apl_refreshes_and_restores_deterministic_csr(make_brain):
    det = make_brain(sensory_input=False, deterministic=True)
    default = make_brain(sensory_input=False, deterministic=False)
    orig_csr = det.csr_weights.copy()

    rs.init_worker(_apl_spec())
    try:
        rs._BRAINS.clear()
        rs._BRAINS[(False, 1)] = default
        want = rs.apl(1.0, 1.0)

        rs._BRAINS.clear()
        rs._BRAINS[(False, 1)] = det
        got = rs.apl(1.0, 1.0)

        assert want[0]["responding"] == 1.0
        assert got[0]["responding"] == want[0]["responding"]
        assert got[0]["effect"] == pytest.approx(want[0]["effect"])
        # Construction-time CSR weights are restored on exit.
        assert np.array_equal(det.csr_weights, orig_csr)
    finally:
        rs._BRAINS.clear()


def test_apl_refreshes_and_restores_cuda_snapshot(make_brain, monkeypatch):
    uploads = []

    def fake_csr_matrix(W):
        uploads.append(W.data.copy())
        return ("cuda-csr", W)

    sparse_mod = types.SimpleNamespace(csr_matrix=fake_csr_matrix)
    monkeypatch.setitem(sys.modules, "cupyx", types.SimpleNamespace(scipy=types.SimpleNamespace(sparse=sparse_mod)))
    monkeypatch.setitem(sys.modules, "cupyx.scipy", types.SimpleNamespace(sparse=sparse_mod))
    monkeypatch.setitem(sys.modules, "cupyx.scipy.sparse", sparse_mod)

    brain = make_brain(sensory_input=False)
    orig_weights = brain.weights.copy()

    def step_checking_cuda_snapshot(inject=()):
        brain.device = "cpu"
        try:
            return orig_step(inject=inject)
        finally:
            brain.device = "cuda"

    orig_step = brain.step
    monkeypatch.setattr(brain, "step", step_checking_cuda_snapshot)
    brain.device = "cuda"
    brain._W = ("cuda-csr", "initial")

    rs.init_worker(_apl_spec())
    try:
        rs._BRAINS.clear()
        rs._BRAINS[(False, 1)] = brain
        rs.apl(1.0, 1.0)
    finally:
        rs._BRAINS.clear()

    # Uploaded once with APL scaled to 0, and once on finally restore.
    assert len(uploads) == 2
    assert not np.array_equal(uploads[0], uploads[1])
    assert np.array_equal(brain.weights, orig_weights)
