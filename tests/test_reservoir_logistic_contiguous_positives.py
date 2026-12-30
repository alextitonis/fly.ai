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


def test_stratified_folds_and_logistic_readout_handle_small_datasets():
    from flybrain.reservoir import folds

    # Small balanced (4/4), imbalanced (3/2), and minimal (1/1) class counts < k=5
    for y_small in (
        np.array([0, 0, 0, 0, 1, 1, 1, 1]),
        np.array([0, 0, 0, 1, 1]),
        np.array([0, 1]),
    ):
        splits = list(folds(len(y_small), k=5, stratify=y_small))
        assert len(splits) == min(5, len(y_small))
        seen = np.sort(np.concatenate([te for _, te in splits]))
        np.testing.assert_array_equal(seen, np.arange(len(y_small)))

    # End-to-end Readout.fit on 4/4 and 3/2 where every class has < 5 samples
    rng = np.random.default_rng(7)
    for y_fit in (np.array([0, 0, 0, 0, 1, 1, 1, 1]), np.array([0, 0, 0, 1, 1])):
        X_fit = rng.normal(0.0, 0.1, size=(len(y_fit), 4)).astype(np.float32)
        X_fit[y_fit == 1, 0] += 3.0
        r = Readout.fit(X_fit, y_fit, kind="logistic", components=(2, None), lambdas=(1e-1, 1.0))
        assert np.isfinite(r.cv_score) and r.cv_score > 0.9

    with pytest.raises(ValueError, match="stratify has 3 labels for 4 samples"):
        list(folds(4, stratify=np.array([0, 1, 0])))
