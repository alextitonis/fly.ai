"""Regression test: multi-context sleep must preserve per-context training rows when drawing held."""
import numpy as np

from flybrain.sleep import RidgeHeads, Sleeper


def test_multicontext_first_night_keeps_small_context_training_row():
    rng = np.random.default_rng(0)
    X_s = np.c_[rng.normal(0.0, 0.1, (30, 2)), np.ones(30), np.zeros(30)]
    y_s = np.full(30, 5.0)
    X_w = np.array([[0.0, 0.0, 0.0, 1.0]])
    y_w = np.array([-7.0])

    # Default hold_out=0.1 seed where winter's single row hits the forgetting draw
    # while summer has non-held training rows.
    for sd in range(200):
        draw = np.random.default_rng(sd).random(31) < 0.1
        if draw[-1] and (~draw[:-1]).any():
            chosen_seed = sd
            break

    s = Sleeper(RidgeHeads(1e-4), experts=True, hold_out=0.1, seed=chosen_seed)
    s.wake(X_s, y_s, "summer")
    s.wake(X_w, y_w, "winter")
    s.sleep()

    assert s.memory.rows("winter") == 1
    assert s.memory.old("winter")[0] is None
    shared_pred = float(s.learner.predict(s.chains["all"], X_w)[0])
    assert abs(shared_pred - (-7.0)) < 0.1


def test_multicontext_consolidation_does_not_starve_new_two_row_context():
    X_s = np.tile(np.array([[1.0, 0.0]]), (30, 1))
    y_s = np.full(30, 3.0)
    X_w = np.tile(np.array([[0.0, 1.0]]), (2, 1))
    y_w = np.full(2, -6.0)

    for sd in range(200):
        rng = np.random.default_rng(sd)
        _ = rng.random(20) < 0.1
        draw2 = rng.random(32) < 0.1
        if draw2[30] and (~draw2[:22]).any():
            chosen_seed = sd
            break

    s = Sleeper(RidgeHeads(1e-4), hold_out=0.1, seed=chosen_seed)
    s.wake(X_s[:20], y_s[:20], "summer")
    s.sleep()

    s.wake(X_s, y_s, "summer")
    s.wake(X_w, y_w, "winter")
    rep = s.sleep()["chains"]["all"]

    assert rep["accepted"] is True
    assert abs(float(s.predict(X_w[:1])[0]) - (-6.0)) < 0.5
