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
    row_strength = np.asarray(abs(original).sum(1)).ravel()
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
            # Strength-matched: every neuron's total input strength is the
            # connectome's, so only who connects to whom differs. Without
            # this, dropping match_input_strength entirely passed this test
            # (row strengths off by up to ~4.7 on this fixture).
            ctrl_strength = np.asarray(abs(wirings[net]).sum(1)).ravel()
            assert np.allclose(ctrl_strength, row_strength, atol=1e-5), net
            # No duplicate (post, pre) pairs: nnz alone would count a stored
            # duplicate as a connection the connectome does not have.
            coo = wirings[net].tocoo()
            pairs = set(zip(coo.row.tolist(), coo.col.tolist()))
            assert len(pairs) == wirings[net].nnz, net
        # Rewired permutes postsynaptic targets, so in-degree is preserved
        # exactly; the other two controls do not promise that.
        rewired = wirings["rewired"].tocsr()
        assert np.array_equal(np.diff(rewired.indptr), np.diff(original.indptr))


def test_mixed_sign_connectome_column_does_not_break_check_wiring():
    # Rewired keeps each presynaptic neuron's own weights, so a mixed-sign
    # column in the connectome stays mixed there; check_wiring must not
    # reject the benchmark for the input presynaptic_signs anticipates.
    original = _connectome()
    coo = original.tocoo()
    data = coo.data.copy()
    col = int(coo.col[0])
    same_col = coo.col == col
    assert same_col.sum() > 1
    data[np.flatnonzero(same_col)[0]] *= -1
    mixed = sparse.csr_matrix((data, (coo.row, coo.col)), shape=original.shape, dtype=np.float32)
    assert bench.mixed_sign_columns(mixed) == 1
    wirings = bench.control_wirings(mixed, 0)
    bench.check_wiring(wirings)  # must not raise on rewired
    assert bench.mixed_sign_columns(wirings["rewired"]) >= 1
    assert bench.mixed_sign_columns(wirings["weight-shuffle"]) == 0
    assert bench.mixed_sign_columns(wirings["erdos-renyi"]) == 0


def test_eye_accuracy_train_order_mixes_classes_for_readout_cv(monkeypatch):
    # eye_accuracy builds its stratified train split class by class; fed to
    # Readout.fit in that order, plain k-fold CV holds out class blocks
    # (folds of [0], [0, 1], [1], [1, 2], [2] on balanced data), so the
    # components/lambda choice is scored on folds missing whole classes.
    # The split members must stay stratified, but their order must mix.
    captured = {}

    class FakeReadout:
        @staticmethod
        def fit(X, y, kind=None, components=None, lambdas=None):
            captured["y"] = np.asarray(y)

            class _R:
                def predict(self, X):
                    return np.zeros((len(X), 3))

            return _R()

    monkeypatch.setattr(bench, "Readout", FakeReadout)
    y = np.repeat(np.arange(3), 60)
    X = np.random.default_rng(0).normal(size=(180, 4))
    _acc, n_test = bench.eye_accuracy(X, y, seed=0)
    labels = captured["y"].argmax(1)
    assert [int((labels == c).sum()) for c in range(3)] == [45, 45, 45]
    assert n_test == 45
    for fold in np.array_split(labels, 5):   # Readout.fit's default k
        assert set(fold.tolist()) == {0, 1, 2}


def test_digit_readout_sample_excludes_every_orn_type():
    # Every ORN type carries a digit pixel, so no ORN neuron may sit in the
    # readout sample: it would read its own input channel. (The sample used
    # to exclude only the first ten ORN types, a leftover from the dropped
    # memory-capacity task, whose input those ten types were.)
    ct = np.array(["R1-6"] * 60 + [f"ORN_T{i:02d}" for i in range(53) for _ in range(50)]
                  + ["cb_intrinsic"] * 5000)
    visual = np.arange(60)
    sample, orn_types = bench.readout_sample(ct, visual, size=2000)
    assert len(orn_types) == 53
    assert len(sample) == 2000
    assert not np.char.startswith(ct[sample], "ORN_").any()
    assert not np.isin(sample, visual).any()
