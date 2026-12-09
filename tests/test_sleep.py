"""pytest tests/test_sleep.py -q -- flybrain.sleep: no forgetting across contexts, the gate, memory, heads."""
import numpy as np
import pytest

from flybrain.reservoir import fit_ridge
from flybrain.sleep import Memory, RidgeHeads, Sleeper, dream, r2

D = 20


def _world(seed=0):
    rng = np.random.default_rng(seed)
    W = {"summer": rng.normal(size=D) * (np.arange(D) < 10), "winter": rng.normal(size=D) * (np.arange(D) >= 10)}

    def day(season, n=300):
        X = rng.normal(size=(n, D))
        X[:, :10] *= 1 if season == "summer" else 0.3
        X[:, 10:] *= 1 if season == "winter" else 0.3
        return X, X @ W[season] + rng.normal(0, 0.5, n)
    return day


def test_experts_remember_a_season_that_plain_retraining_forgets():
    day = _world()
    test = {s: day(s, 1000) for s in ("summer", "winter")}
    s = Sleeper(RidgeHeads(1e-2), experts=True)
    for season in ["summer"] * 3 + ["winter"] * 3:
        X, y = day(season)
        s.wake(X, y, season)
        s.sleep()
    w, b = fit_ridge(X, y, 1e-2)                         # plain: only the last day
    assert r2(test["summer"][1], test["summer"][0] @ w + b) < 0.2
    for season, (Xt, yt) in test.items():
        assert r2(yt, s.predict(Xt, season)) > 0.9, season


def test_heads_grow_and_old_heads_stay():
    day = _world()
    X, y = day("summer")
    L = RidgeHeads()
    m = L.fit(X, y)
    m2 = L.fit(*day("winter"), init=m)
    assert L.size(m2) == 2 and m2[0] is m[0]


def test_gate_refuses_a_model_that_forgets():
    day = _world()
    s = Sleeper(RidgeHeads(1e-2), old_tol=0.0)
    for _ in range(3):
        s.wake(*day("summer"), "summer")
        s.sleep()
    X, y = day("winter", 600)
    s.wake(X, y * 5, "winter")                           # a loud new context that would drown the old one
    rep = s.sleep()["chains"]["all"]
    assert rep["accepted"] is False and any("forgets" in w for w in rep["why"])


def test_memory_samples_contexts_evenly_and_dream():
    m = Memory(cap=500, hold_out=0.0)
    m.add(np.zeros((1000, 2)), np.zeros(1000), ["a"] * 1000)
    m.add(np.ones((50, 2)), np.ones(50), ["b"] * 50)
    X, y = m.sample(200)
    assert len(y) == 200 and y.sum() == 50 and m.rows("a") == 500
    assert dream(np.full(10, -1.0))["p_worse"] == 1.0


def test_experts_predict_multi_output_and_empty_batches():
    day = _world(seed=1)
    s = Sleeper(RidgeHeads(1e-2), experts=True)
    for season in ["summer"] * 2 + ["winter"] * 2:
        X, y = day(season)
        Y = np.column_stack([y, -2.0 * y])
        s.wake(X, Y, season)
        s.sleep()

    Xs, ys = day("summer", 80)
    Xw, yw = day("winter", 80)
    pred_s = s.predict(Xs, "summer")
    assert pred_s.shape == (80, 2)
    assert r2(ys, pred_s[:, 0]) > 0.9
    assert np.allclose(pred_s[:, 1], -2.0 * pred_s[:, 0], atol=1e-5)

    X_mix = np.concatenate([Xs[:5], Xw[:5], Xs[5:8]])
    ctx_mix = ["summer"] * 5 + ["winter"] * 5 + ["spring"] * 3   # unseen context falls back to shared chain
    pred_mix = s.predict(X_mix, ctx_mix)
    assert pred_mix.shape == (13, 2)
    assert np.allclose(pred_mix[:5], pred_s[:5])
    assert np.allclose(pred_mix[5:10], s.predict(Xw[:5], "winter"))
    assert np.allclose(pred_mix[10:], s.predict(Xs[5:8]))

    pred_empty = s.predict(Xs[:0], [])
    assert pred_empty.shape == (0, 2)


@pytest.mark.parametrize(
    "held_out",
    [np.zeros(5), np.r_[np.full(6, 0.5), np.full(5, 10.0)]],
    ids=["one-block", "two-uneven-blocks"],
)
def test_gate_refuses_a_recent_regression_on_a_small_holdout(held_out):
    # The second case has a positive mean block delta but worse MSE over all 11 rows.
    learner = RidgeHeads()
    n_val = len(held_out)
    X = np.zeros((4 * n_val, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))))
    s.wake(X, np.r_[np.full(3 * n_val, 10.0), held_out])

    gate = s.sleep()["chains"]["all"]

    assert gate["recent"]["blocks"] == n_val // 5
    assert gate["recent"]["p_worse"] is None
    assert gate["accepted"] is False
    assert gate["why"] == ["worse on tonight's held-out rows"]
    np.testing.assert_allclose(s.predict(X[-n_val:]), 0)


def test_gate_accepts_a_recent_improvement_on_a_small_holdout():
    learner = RidgeHeads()
    X = np.zeros((20, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))))
    s.wake(X, np.full(len(X), 10.0))

    gate = s.sleep()["chains"]["all"]

    assert gate["recent"]["blocks"] == 1
    assert gate["recent"]["p_worse"] is None
    assert gate["accepted"] is True
    np.testing.assert_allclose(s.predict(X[-5:]), 10)


def test_gate_refuses_a_candidate_when_the_metric_is_undefined_on_constant_targets():
    # r2 is NaN when the held-out targets never vary, so the strict `<`
    # comparisons in the gate can never fire and any candidate is accepted,
    # however much worse it is on tonight's held-out rows.
    learner = RidgeHeads()
    X = np.zeros((20, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))), metric=r2)
    s.wake(X, np.r_[np.full(15, 10.0), np.ones(5)])   # held-out rows: y = 1.0 throughout

    gate = s.sleep()["chains"]["all"]

    assert gate["accepted"] is False
    assert "worse on tonight's held-out rows" in gate["why"]
    np.testing.assert_allclose(s.predict(X[-5:]), 0)


def test_gate_refuses_a_candidate_when_the_metric_is_undefined_on_one_block():
    # A mixed holdout: four varying blocks where the candidate is better,
    # plus one constant block where r2 is NaN for both models. dream()
    # drops the non-finite block diff before p_worse is computed, so the
    # gate sees only the four good blocks (p_worse 0.0) and accepts a
    # candidate it could not fully score — the constant block, where the
    # candidate predicts 10 on a 1.0 target, is invisible to it.
    learner = RidgeHeads()
    X = np.zeros((100, 1))
    s = Sleeper(learner, model=learner.fit(X, np.zeros(len(X))), metric=r2)
    held = np.r_[np.tile([9.0, 10.0, 11.0, 10.0, 9.0], 4), np.ones(5)]
    s.wake(X, np.r_[np.full(75, 10.0), held])

    gate = s.sleep()["chains"]["all"]

    assert gate["recent"]["blocks"] == 4
    assert gate["recent"]["p_worse"] == 0.0
    assert gate["accepted"] is False
    assert gate["why"] == ["metric is undefined on some held-out blocks"]
    np.testing.assert_allclose(s.predict(X[-5:]), 0)


def test_a_day_with_no_examples_is_nothing_learned_not_a_crash():
    # zero rows used to die in fit_ridge (LinAlgError: Singular matrix),
    # on the first night and on a later night alike.
    s = Sleeper(RidgeHeads(1e-2))
    s.wake(np.zeros((0, D)), np.zeros(0))
    assert s.sleep() == {"night": 0, "skipped": "nothing learned today"}
    assert s.nights == 0 and s.model is None
    day = _world()
    X, y = day("summer")
    s.wake(X, y, "summer")
    s.sleep()
    model_before = s.model
    s.wake(np.zeros((0, D)), np.zeros(0))
    assert s.sleep() == {"night": 1, "skipped": "nothing learned today"}
    assert s.nights == 1 and s.model is model_before


def test_predict_before_any_sleep_fails_saying_so():
    # predicting on a sleeper that never slept used to die with a bare
    # KeyError('all'): there is no model at all yet, not a missing chain.
    s = Sleeper(RidgeHeads(1e-2))
    with pytest.raises(RuntimeError, match="no model yet"):
        s.predict(np.zeros((2, D)))
    with pytest.raises(RuntimeError, match="no model yet"):
        s.predict(np.zeros((2, D)), "summer")
