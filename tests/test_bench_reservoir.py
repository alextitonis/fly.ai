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


def test_digit_pixel_selection_never_uses_held_out_images():
    labels = np.repeat(np.arange(10), 4)
    images = np.zeros((len(labels), 2))
    images[:, 0] = labels / 100  # small but nonzero training variance
    for seed in (0, 1):
        train, test, pixels = bench.digit_split(images, labels, 1, seed)
        np.testing.assert_array_equal(np.bincount(labels[train]), np.full(10, 3))
        np.testing.assert_array_equal(np.sort(np.r_[train, test]), np.arange(len(labels)))
        np.testing.assert_array_equal(pixels, [0])

        # Only the test images light up pixel 1. Including even one in
        # feature selection would make it outrank pixel 0.
        changed = images.copy()
        changed[test, 1] = 1
        for before, after in zip((train, test, pixels), bench.digit_split(changed, labels, 1, seed)):
            np.testing.assert_array_equal(after, before)
