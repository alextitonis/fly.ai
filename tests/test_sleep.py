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


def test_memory_add_accepts_one_context_label_for_all_rows():
    # Sleeper.wake/predict take one label for the whole batch; Memory.add used
    # to read a bare label as an iterable of labels, match no row against any
    # of its characters, and silently drop every row it was given.
    m = Memory(cap=100, hold_out=0.0)
    m.add(np.ones((5, 2)), np.arange(5.0), "summer")
    assert m.rows("summer") == 5
    X, y = m.sample(5, only="summer")
    assert sorted(y.tolist()) == [0.0, 1.0, 2.0, 3.0, 4.0]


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


def test_new_expert_starts_from_the_shared_model_as_of_last_night():
    # The shared chain sleeps first, so a context that first appears tonight used
    # to start from a shared model already trained on tonight's rows: its train
    # rows were fitted twice (once in the shared head, once as the expert's
    # residual head) and, depending on row order, its held-out rows were in the
    # shared training slice, so the gate was not held out at all. Here that left
    # only noise for the expert head and the gate refused the new expert outright.
    rng = np.random.default_rng(0)
    w = rng.normal(size=5)

    def rows(n):
        X = rng.normal(size=(n, 5))
        return X, X @ w + 0.01 * rng.normal(size=n)

    s = Sleeper(RidgeHeads(1e-2), experts=True, prune_every=100)
    s.wake(*rows(400), "A")
    s.sleep()
    shared_last_night = s.chains["all"]
    X, y = rows(400)
    s.wake(X, y, np.array(["A", "B"] * 200, dtype=object))   # B first appears, mixed with A
    rep = s.sleep()
    assert rep["chains"]["B"]["accepted"] is True
    expert_b = s.chains[("expert", "B")]
    assert expert_b[0] is shared_last_night[0]               # extends last night's shared model
    Xt, yt = rows(1000)
    assert r2(yt, s.predict(Xt, "B")) > 0.99


def test_wake_rejects_rows_that_do_not_line_up():
    # A night whose y or per-row contexts do not match X used to be stored
    # happily and then blow up inside sleep() -- after the night had been
    # counted and the shared chain retrained, so a retry trained it again.
    s = Sleeper(RidgeHeads(1e-2), experts=True)
    X, y = _world()("summer", 40)
    with pytest.raises(ValueError, match="rows"):
        s.wake(X, y[:30], "summer") # y shorter than X
    with pytest.raises(ValueError, match="labels"):
        s.wake(X, y, ["summer"] * 20) # one label per row, but only 20 of them
    with pytest.raises(ValueError, match="2-D"):
        s.wake(X[0], y[:1], "summer") # one flat sample is not a batch of rows
    assert s.nights == 0 and s.model is None # nothing was stored
    s.wake(X, y, "summer")
    assert s.sleep()["night"] == 1 # the good night still sleeps, counted once

    m = Memory(cap=100, hold_out=0.0)
    with pytest.raises(ValueError, match="rows"):
        m.add(X, y[:10], "summer")
    with pytest.raises(ValueError, match="labels"):
        m.add(X, y, ["summer"] * 3)
    assert m.rows() == 0 # a refused add leaves the memory empty


def test_a_failed_sleep_leaves_the_sleeper_as_it_was():
    # If fitting tonight's candidate raises, the night must not half-happen:
    # nights was already counted and the shared chain already replaced, so
    # calling sleep() again fitted a second head on the same rows.
    class FlakyHeads(RidgeHeads):
        armed = False

        def fit(self, X, y, init=None):
            if self.armed:
                raise RuntimeError("fit blew up")
            return super().fit(X, y, init=init)

    learner = FlakyHeads(1e-2)
    s = Sleeper(learner, experts=True, prune_every=100)
    X, y = _world()("summer", 120)
    s.wake(X, y, "summer")
    s.sleep()
    night_one = s.chains["all"]

    learner.armed = True
    X, y = _world()("winter", 120)
    s.wake(X, y, "winter")
    with pytest.raises(RuntimeError, match="fit blew up"):
        s.sleep()
    assert s.nights == 1 and len(s.history) == 1
    assert s.chains["all"] is night_one and s.model is night_one

    learner.armed = False
    rep = s.sleep() # the same buffered night, retried
    assert rep["night"] == 2 and s.nights == 2
    # night two fitted once: the shared chain grew by at most the one head its
    # gate accepted (before the fix the retry fitted a second head on top of
    # the failed attempt's, for three in all), and the new winter expert
    # extends night one's shared model
    assert s.learner.size(s.chains["all"]) == rep["chains"]["all"]["size"] <= 2
    assert s.chains["all"][0] is night_one[0]
    assert s.chains[("expert", "winter")][0] is night_one[0]


def test_a_failed_expert_fit_discards_the_shared_candidate_too():
    # The shared chain sleeps first, so a failure in an expert's fit is a late
    # failure: the shared candidate already exists. Rollback must discard it,
    # not just refuse the expert, or the retry would extend a model fitted on
    # rows whose night never completed.
    class LateFlakyHeads(RidgeHeads):
        fits_left = None

        def fit(self, X, y, init=None):
            if self.fits_left is not None:
                if self.fits_left == 0:
                    raise RuntimeError("expert fit blew up")
                self.fits_left -= 1
            return super().fit(X, y, init=init)

    learner = LateFlakyHeads(1e-2)
    s = Sleeper(learner, experts=True, prune_every=100)
    s.wake(*_world()("summer", 120), "summer")
    s.sleep()
    night_one = s.chains["all"]
    memory_rows = s.memory.rows()

    learner.fits_left = 1 # the shared fit succeeds, the expert fit raises
    s.wake(*_world()("winter", 120), "winter")
    with pytest.raises(RuntimeError, match="expert fit blew up"):
        s.sleep()
    assert s.nights == 1 and len(s.history) == 1
    assert s.chains["all"] is night_one # the shared candidate was discarded
    assert ("expert", "winter") not in s.chains
    assert s.memory.rows() == memory_rows

    learner.fits_left = None
    rep = s.sleep() # the same buffered night, retried
    assert rep["night"] == 2 and s.nights == 2
    assert s.chains[("expert", "winter")][0] is night_one[0]
    seen = sum(v[2] for store in (s.memory.train, s.memory.held) for v in store.values())
    assert seen == 240 # each night's rows remembered once, not twice


def test_a_failed_memory_add_leaves_no_rows_behind():
    # memory.add stores one context at a time and runs after every fit, so a
    # failure inside it is the latest failure a night can have: the chains
    # roll back, but without a memory snapshot the first context's rows stay
    # stored and the retry adds them a second time (and rehearses on them).
    s = Sleeper(RidgeHeads(1e-2), experts=True, prune_every=100, hold_out=0.5)
    s.wake(*_world()("summer", 100), "summer")
    s.sleep()
    night_one = s.chains["all"]

    def seen_total():
        return sum(v[2] for store in (s.memory.train, s.memory.held) for v in store.values())

    before = (s.memory.rows(), seen_total())
    real_add = s.memory._add
    calls = {"n": 0}

    def flaky_add(store, ctx, X, y):
        calls["n"] += 1
        if calls["n"] == 3: # summer stored, winter's first store raises
            raise RuntimeError("memory add blew up")
        return real_add(store, ctx, X, y)

    s.memory._add = flaky_add
    s.wake(*_world()("summer", 100), "summer")
    s.wake(*_world()("winter", 100), "winter")
    with pytest.raises(RuntimeError, match="memory add blew up"):
        s.sleep()
    assert s.nights == 1 and len(s.history) == 1
    assert s.chains["all"] is night_one
    assert (s.memory.rows(), seen_total()) == before # nothing half-remembered

    s.memory._add = real_add
    rep = s.sleep() # the same buffered night, retried
    assert rep["night"] == 2 and s.nights == 2
    assert seen_total() == before[1] + 200 # tonight's rows remembered once
