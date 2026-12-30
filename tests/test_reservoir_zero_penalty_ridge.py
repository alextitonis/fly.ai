"""A zero ridge penalty should give least squares even for dependent columns."""
import numpy as np
import pytest

from flybrain import Readout, fit_ridge


def test_duplicate_features_split_the_weight_and_keep_the_intercept():
    x = np.arange(5.0)
    X = np.column_stack([x, x])
    w, b = fit_ridge(X, 4 * x + 3, lam=0)
    np.testing.assert_allclose(w, [2, 2])
    assert b == pytest.approx(3)


def test_silent_features_give_each_output_its_own_mean():
    y = np.array([[0, 8], [2, 4], [4, 6]])
    w, b = fit_ridge(np.zeros((3, 4)), y, lam=0)
    np.testing.assert_array_equal(w, np.zeros((2, 4)))
    np.testing.assert_allclose(b, [2, 6])


def test_zero_penalty_in_cv_grid_with_a_silent_neuron():
    x = np.arange(10.0)
    X = np.column_stack([x, np.zeros_like(x)])
    model = Readout.fit(X, 2 * x + 1, components=(None,), lambdas=(0.1, 0.0))
    assert model.lam == 0
    np.testing.assert_allclose(model.predict(X), 2 * x + 1)
