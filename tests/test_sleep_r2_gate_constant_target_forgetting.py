"""Regression test for Sleeper(..., metric=r2) gates on constant/resting target contexts."""
import numpy as np

from flybrain.sleep import RidgeHeads, Sleeper, r2


def test_r2_forgetting_gate_refuses_corruption_of_constant_resting_context():
    rng = np.random.default_rng(0)
    X_rest = rng.normal(size=(80, 4))
    y_rest = np.zeros(80)  # quiet baseline context (0 Hz target, zero target variance)

    s = Sleeper(RidgeHeads(1e-2), metric=r2, old_tol=0.05)
    s.wake(X_rest, y_rest, "rest")
    first = s.sleep()["chains"]["all"]
    assert first["accepted"] is True
    np.testing.assert_allclose(s.predict(X_rest[:5]), 0.0, atol=1e-6)

    # Loud new context shifts shared predictions far away from 0 Hz on "rest".
    # With r2 returning NaN on zero-variance oy, `sc < so - old_tol` evaluated
    # `NaN < NaN` == False and silently accepted catastrophic forgetting.
    s.wake(np.ones((80, 4)), np.full(80, 100.0), "burst")
    gate = s.sleep()["chains"]["all"]
    assert gate["accepted"] is False
    assert any("forgets rest" in reason for reason in gate["why"])
    np.testing.assert_allclose(s.predict(X_rest[:5]), 0.0, atol=1e-6)


def test_r2_recent_gate_refuses_regression_on_constant_tonight_holdout():
    learner = RidgeHeads(1e-2)
    X = np.zeros((20, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))), metric=r2, hold_out=0.0)
    # First 15 train rows jump to 10.0 while the newest 5 held-out rows return to 0.0.
    s.wake(X, np.r_[np.full(15, 10.0), np.zeros(5)], "rest")
    gate = s.sleep()["chains"]["all"]
    assert gate["recent"]["p_worse"] is None
    assert gate["accepted"] is False
    assert "worse on tonight's held-out rows" in gate["why"]
    np.testing.assert_allclose(s.predict(X[-5:]), 0.0, atol=1e-6)


def test_r2_recent_gate_refuses_regression_hidden_in_constant_blocks():
    # Tonight's held-out slice mixes constant blocks (r2 undefined, so their
    # block differences are NaN and dream() drops them) with varying blocks.
    # Enough varying blocks remain for the bootstrap to run, so the gate used
    # to judge only those: a candidate far worse on the constant majority --
    # and worse on the held-out rows overall -- was accepted.
    learner = RidgeHeads(1e-2)
    X = np.zeros((200, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))), metric=r2, hold_out=0.0)
    y_val = np.r_[np.zeros(35), np.tile([9.0, 11.0, 9.0, 11.0, 10.0], 3)]
    s.wake(X, np.r_[np.full(150, 10.0), y_val], "rest")
    gate = s.sleep()["chains"]["all"]
    assert gate["recent"]["blocks"] == 3
    assert gate["recent"]["p_worse"] == 0.0
    assert gate["accepted"] is False
    assert "worse on tonight's held-out rows" in gate["why"]
    np.testing.assert_allclose(s.predict(X[-5:]), 0.0, atol=1e-6)


def test_r2_recent_gate_accepts_candidate_better_overall_despite_constant_blocks():
    # The constant-block fallback must not block a candidate that is better
    # on tonight's held-out rows overall: here the varying rows dominate and
    # the candidate (predicting ~10) beats the current model (predicting 0).
    learner = RidgeHeads(1e-2)
    X = np.zeros((200, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))), metric=r2, hold_out=0.0)
    y_val = np.r_[np.zeros(15), np.tile([9.0, 11.0, 9.0, 11.0, 10.0], 7)]
    s.wake(X, np.r_[np.full(150, 10.0), y_val], "rest")
    gate = s.sleep()["chains"]["all"]
    assert gate["recent"]["blocks"] == 7
    assert gate["accepted"] is True
    np.testing.assert_allclose(s.predict(X[-5:]), 10.0, atol=1e-6)
