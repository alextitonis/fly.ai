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


def test_refused_new_expert_starts_as_the_current_shared_model():
    # A context that first appears tonight builds its expert candidate from last
    # night's shared model (see the test above). If the gate refuses that
    # candidate, the expert "starts as the shared one" -- but it used to keep
    # last night's shared model, ignoring the shared update accepted the same
    # night, so the new context predicted worse than a context never seen at
    # all (which falls back to the current shared chain).
    def rows(n, feat, coef):
        X = np.zeros((n, 2))
        X[:, feat] = np.tile([1.0, -1.0], n // 2)
        return X, coef * X[:, feat]

    s = Sleeper(RidgeHeads(1e-2), experts=True, prune_every=100)
    s.wake(*rows(400, 0, 2.0), "A")
    s.sleep()
    # B first appears and drifts within the day (4 -> 0), so its expert
    # candidate, fitted on the first 300 rows, is refused on the held-out 100.
    # The shared chain trains on all of tonight's rows and is accepted.
    Xb = np.vstack([rows(300, 1, 4.0)[0], rows(100, 1, 0.0)[0]])
    yb = np.concatenate([rows(300, 1, 4.0)[1], rows(100, 1, 0.0)[1]])
    s.wake(Xb, yb, "B")
    s.wake(*rows(400, 0, 2.0), "A")
    rep = s.sleep()
    assert rep["chains"]["all"]["accepted"] is True
    assert rep["chains"]["B"]["accepted"] is False
    pt = np.array([[0.0, 1.0]])
    assert s.predict(pt, "B") == s.predict(pt, "never-seen") == s.predict(pt)
    assert s.predict(pt, "B")[0] > 2.0        # the shared update was not thrown away


def test_memory_add_never_holds_out_a_trained_row():
    # The held share is only ever used to check for forgetting, so a row a live
    # model trained on must not join it: the incumbent would be scored on rows
    # it memorised and the candidate on rows it never saw.
    ids = np.arange(400.0)
    X = ids[:, None]
    trained = np.zeros(400, bool)
    trained[:300] = True
    m = Memory(cap=10_000, hold_out=0.1, seed=0)
    m.add(X, ids, "a", trained=trained)
    held_X, _ = m.old("a")
    assert held_X is not None and len(held_X) > 0
    assert set(held_X[:, 0]) <= set(ids[300:])          # only untrained rows held out
    assert m.rows("a") + len(held_X) == 400             # every row still stored once
    # The draw is rescaled over the 100 eligible rows (p = 0.4), so the held
    # count stays near hold_out of the whole batch (~40), not ~10.
    assert len(held_X) >= 30
    # Control: nothing trained -> the split is exactly the old one.
    m_old, m_new = Memory(cap=10_000, hold_out=0.1, seed=0), Memory(cap=10_000, hold_out=0.1, seed=0)
    m_old.add(X, ids, "a")
    m_new.add(X, ids, "a", trained=np.zeros(400, bool))
    assert np.array_equal(m_old.old("a")[0], m_new.old("a")[0])
    assert np.array_equal(m_old.sample(50, "a")[0], m_new.sample(50, "a")[0])


def test_held_slice_has_no_row_the_live_model_trained_on():
    # Night 1 fits every row (no incumbent to gate against), so nothing from it
    # may enter the held slice; night 2's held rows must come from its val slice.
    day = _world()

    def tagged(n, start):
        X, y = day("summer", n)
        return np.column_stack([X, np.arange(start, start + n)]), y

    s = Sleeper(RidgeHeads(1e-2))
    s.wake(*tagged(300, 0), "summer")
    s.sleep()
    assert s.memory.old("summer") == (None, None)       # all 300 rows were trained on
    s.wake(*tagged(300, 300), "summer")
    rep = s.sleep()["chains"]["all"]
    assert rep["accepted"] is True
    held_X, _ = s.memory.old("summer")
    assert held_X is not None and len(held_X) > 0
    assert set(held_X[:, -1]) <= set(range(525, 600))   # night 2's last-25% val rows only


def test_experts_context_named_all_does_not_overwrite_shared_chain_report():
    # wake()'s default context is "all". With experts=True, storing the expert
    # report under report["chains"][c] overwrote the shared "all" chain's report
    # — so a refused shared update could be reported as accepted (or vice versa).
    day = _world(seed=2)
    s = Sleeper(RidgeHeads(1e-2), experts=True, old_tol=0.0, prune_every=100)
    for _ in range(3):
        s.wake(*day("summer"), "summer")
        s.sleep()
    X_all, y_all = day("winter", 600)
    s.wake(X_all, y_all * 5)                  # default context="all"; loud enough to make shared chain forget "summer"
    shared_before = s.chains["all"]
    rep = s.sleep()

    assert s.chains["all"] is shared_before   # shared chain was refused
    assert rep["chains"]["all"]["accepted"] is False
    assert any("forgets summer" in w for w in rep["chains"]["all"]["why"])
    assert ("expert", "all") in rep["chains"]
    assert rep["chains"][("expert", "all")]["mode"] == "consolidate"
    assert rep["chains"][("expert", "all")]["accepted"] is True



def test_a_small_night_still_holds_out_a_row_for_the_gate():
    # int(3 * 0.25) == 0: a three-row night used to train on every row
    # and skip the tonight held-out gate entirely, however bad the
    # candidate was on those rows. One row must be held out whenever a
    # train row remains.
    s = Sleeper(RidgeHeads(1e-2), prune_every=100)
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 2))
    s.wake(X, X[:, 0] * 2.0, "A")
    s.sleep()
    # Tonight: two rows from a flipped regime, then one row from the
    # old regime. The old-regime row is the newest, so it is the
    # held-out row: the candidate, pulled toward the flipped rows,
    # predicts it worse than the current model and must be refused.
    Xt = np.array([[1.0, 0.0], [-1.0, 0.0], [1.0, 0.0]])
    yt = np.array([10.0, -10.0, 2.0])
    s.wake(Xt, yt, "A")
    rep = s.sleep()
    assert rep["chains"]["all"]["accepted"] is False
    assert "recent" in rep["chains"]["all"]
