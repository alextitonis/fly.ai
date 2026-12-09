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


def test_dream_tie_is_not_worse_so_identical_prune_is_accepted():
    # A candidate tied on every held-out block (diff == 0) is not worse:
    # dream() used `means <= 0`, giving p_worse = 1.0 and refusing prunes forever.
    assert dream(np.zeros(10))["p_worse"] == 0.0
    assert dream(np.full(10, -1.0))["p_worse"] == 1.0

    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 4))
    y = np.full(200, 5.0)
    s = Sleeper(RidgeHeads(1e-2), max_size=2, prune_every=100)
    s.wake(X, y, "a")
    assert s.sleep()["chains"]["all"]["size"] == 1
    s.wake(X, y, "a")
    r2_rep = s.sleep()["chains"]["all"]
    assert r2_rep["mode"] == "consolidate" and r2_rep["accepted"] is True and r2_rep["size"] == 2
    s.wake(X, y, "a")
    r3_rep = s.sleep()["chains"]["all"]
    assert r3_rep["mode"] == "prune"
    assert r3_rep["recent"]["blocks"] >= 3 and r3_rep["recent"]["p_worse"] == 0.0
    assert r3_rep["accepted"] is True and r3_rep["size"] == 1


def test_gate_refuses_nonfinite_candidate_predictions_instead_of_overwriting_model():
    # IEEE 754 comparisons with NaN evaluate to False, so a diverged candidate
    # predicting NaN/inf used to bypass both the recent holdout gate and every
    # old-context forgetting gate and silently corrupt the active model.
    class DivergingOnSecondFit:
        def __init__(self, partial: bool = False):
            self.base = RidgeHeads(1e-2)
            self.partial = partial
            self.calls = 0

        def fit(self, X, y, init=None):
            self.calls += 1
            base_init = None if init is None else init[1]
            if self.calls == 1:
                return ("ok", self.base.fit(X, y, init=base_init))
            return ("bad", self.base.fit(X, y, init=base_init))

        def predict(self, model, X):
            kind, inner = model
            pred = np.asarray(self.base.predict(inner, X), float)
            if kind == "bad":
                if self.partial:
                    pred = pred.copy()
                    pred[0] = np.nan
                    return pred
                return np.full_like(pred, np.nan)
            return pred

        @staticmethod
        def size(model) -> int:
            return len(model[1])

    day = _world(seed=2)
    for partial in (False, True):
        s = Sleeper(DivergingOnSecondFit(partial=partial), old_tol=0.01)
        X1, y1 = day("summer")
        s.wake(X1, y1, "summer")
        assert s.sleep()["chains"]["all"]["accepted"] is True
        healthy_model = s.model

        X2, y2 = day("winter")
        s.wake(X2, y2, "winter")
        rep = s.sleep()["chains"]["all"]
        assert rep["accepted"] is False
        assert s.model is healthy_model
        assert np.isfinite(s.predict(X1)).all()


def test_gate_still_accepts_finite_candidate_when_r2_is_nan_on_constant_old_slice():
    # With metric=r2, a constant-target old slice has variance 0 so both current
    # and candidate scores are NaN even when predictions are finite and exact.
    rng = np.random.default_rng(3)
    X_const = rng.normal(size=(120, 4))
    y_const = np.full(120, 3.0)
    s = Sleeper(RidgeHeads(1e-2), metric=r2, hold_out=0.25)
    s.wake(X_const, y_const, "const")
    assert s.sleep()["chains"]["all"]["accepted"] is True

    X2 = rng.normal(size=(120, 4))
    w = np.array([1.0, -2.0, 0.5, 0.25])
    y2 = X2 @ w
    s.wake(X2, y2, "linear")
    rep = s.sleep()["chains"]["all"]
    assert rep["accepted"] is True
    assert np.isfinite(s.predict(X2)).all()
