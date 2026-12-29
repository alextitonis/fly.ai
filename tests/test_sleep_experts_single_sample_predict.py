"""Regression test for 1-D single-sample predictions (e.g. Trace.features()) in expert Sleeper."""
import numpy as np
import pytest

from flybrain.sleep import RidgeHeads, Sleeper


def test_expert_sleeper_predicts_single_1d_trace_sample_for_scalar_and_multi_output():
    rng = np.random.default_rng(0)
    X_summer = rng.normal(size=(120, 8))
    X_winter = rng.normal(size=(120, 8))
    w_s = np.array([2.0, -1.0, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0])
    w_w = np.array([0.0, 0.0, 0.0, -1.5, 2.5, 0.0, 0.0, 0.0])

    # 1. Scalar target: Trace.features() returns a 1-D (n_features,) vector.
    s1 = Sleeper(RidgeHeads(1e-3), experts=True)
    s1.wake(X_summer, X_summer @ w_s, "summer")
    s1.sleep()
    s1.wake(X_winter, X_winter @ w_w, "winter")
    s1.sleep()

    x = X_summer[0]  # 1-D shape (8,)
    got_s = s1.predict(x, context="summer")
    got_w = s1.predict(x, context="winter")
    got_unseen = s1.predict(x, context="spring")
    assert np.ndim(got_s) == 0
    assert float(got_s) == pytest.approx(float(s1.predict(x[None], context="summer")[0]))
    assert float(got_w) == pytest.approx(float(s1.predict(x[None], context="winter")[0]))
    assert float(got_unseen) == pytest.approx(float(s1.predict(x)))

    # 2. Multi-output target: previously raised ValueError in boolean mask assignment.
    s2 = Sleeper(RidgeHeads(1e-3), experts=True)
    Y_summer = np.column_stack([X_summer @ w_s, -2.0 * (X_summer @ w_s)])
    s2.wake(X_summer, Y_summer, "summer")
    s2.sleep()

    got_multi = s2.predict(x, context="summer")
    assert got_multi.shape == (2,)
    np.testing.assert_allclose(got_multi, s2.predict(x[None], context="summer")[0])
