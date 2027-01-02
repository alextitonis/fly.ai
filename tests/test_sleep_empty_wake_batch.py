import numpy as np
from flybrain.sleep import RidgeHeads, Sleeper


def test_empty_wake_before_real_batch_does_not_crash_sleep():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(12, 4))
    y = X @ np.array([1.0, -0.5, 0.25, 0.0])
    s = Sleeper(RidgeHeads(lam=1e-2), seed=0)
    # An empty polling window (e.g. wake([], [])) followed by a real 2-D batch in the same day
    s.wake([], [], context="morning")
    s.wake(X, y, context="afternoon")
    rep = s.sleep()
    assert rep["night"] == 1
    assert rep["rows"] == 12
    pred = s.predict(X[:3])
    assert pred.shape == (3,)


def test_all_empty_wakes_still_skip_night():
    s = Sleeper(RidgeHeads(lam=1e-2), seed=0)
    s.wake([], [])
    s.wake(np.empty((0, 3)), np.empty(0))
    rep = s.sleep()
    assert rep == {"night": 0, "skipped": "nothing learned today"}
