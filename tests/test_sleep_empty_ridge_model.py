"""pytest tests/test_sleep_empty_ridge_model.py -q -- a zero-head RidgeHeads model predicts zeros, not a scalar."""
import numpy as np

from flybrain.sleep import RidgeHeads, Sleeper


def test_empty_ridge_model_predicts_zero_per_row():
    X = np.zeros((3, 4))
    pred = RidgeHeads.predict([], X)
    assert isinstance(pred, np.ndarray)
    np.testing.assert_array_equal(pred, np.zeros(3))
    np.testing.assert_array_equal(RidgeHeads.predict([], X[:0]), np.zeros(0))


def test_sleeper_seeded_with_empty_model_predicts():
    s = Sleeper(RidgeHeads(), model=[])
    np.testing.assert_array_equal(s.predict(np.zeros((3, 4))), np.zeros(3))
    assert s.predict(np.zeros(4)) == 0.0
