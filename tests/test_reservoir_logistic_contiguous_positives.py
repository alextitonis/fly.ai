import numpy as np
import pytest

from flybrain.reservoir import Readout


def test_ungrouped_logistic_readout_handles_contiguous_late_positives():
    rng = np.random.default_rng(0)
    # 100 chronological steps where positive events occur in the final 20% of the trial.
    y = np.array([0] * 80 + [1] * 20, dtype=np.int64)
    signal = (y == 1).astype(np.float32)[:, None]
    X = rng.normal(0.0, 0.2, size=(100, 12)).astype(np.float32) + 2.5 * signal

    r = Readout.fit(X, y, kind="logistic", components=(5, None), lambdas=(1e-1, 1.0))
    assert r.cv_score > 0.95
    probs = r.predict(X)
    assert probs.shape == (100,)
    assert float(probs[y == 1].mean()) > float(probs[y == 0].mean()) + 0.4


def test_ungrouped_logistic_readout_pools_cleanly_with_two_late_positives():
    rng = np.random.default_rng(42)
    y = np.array([0] * 18 + [1] * 2, dtype=np.int64)
    X = rng.normal(0.0, 0.15, size=(20, 8)).astype(np.float32)
    X[y == 1, 0] += 3.0

    r = Readout.fit(X, y, kind="logistic", components=(3, None), lambdas=(1e-1, 1.0))
    assert np.isfinite(r.cv_score)
    assert r.cv_score > 0.9
