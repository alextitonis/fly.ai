"""pytest tests/test_sleep.py -q -- flybrain.sleep: no forgetting across contexts, the gate, memory, heads."""
import numpy as np
import pytest

from flybrain import sleep as sleep_mod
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


def test_r2_ignores_roundoff_in_constant_targets():
    # The mean of three copies of 0.1 rounds away from 0.1.
    constant = np.full(3, 0.1)
    assert np.isnan(r2(constant, constant))

    # Only the second output varies. Predicting its mean gives R² = 0,
    # even when its variance is smaller than the first column's roundoff.
    y = np.column_stack([constant, [-1e-18, 0.0, 1e-18]])
    pred = np.column_stack([constant, np.zeros(3)])
    assert r2(y, pred) == pytest.approx(0.0)


def test_multi_output_r2_uses_a_separate_baseline_per_target():
    y = np.array([[0., 40.], [2., 44.]])
    baseline = np.broadcast_to(y.mean(axis=0), y.shape)
    assert r2(y, baseline) == pytest.approx(0.0)
    # Predict the first target perfectly, the second at its mean.
    pred = np.column_stack([y[:, 0], baseline[:, 1]])
    assert r2(y, pred) == pytest.approx(1 / 5)
    assert r2(y - [0, 40], pred - [0, 40]) == pytest.approx(1 / 5)


def test_multi_output_r2_gate_catches_reversed_responses():
    X = np.array([[-1.], [1.]])
    y = np.array([[0., 40.], [2., 42.]])
    learner = RidgeHeads()
    s = Sleeper(learner, model=learner.fit(X, y), metric=r2, hold_out=1.0)
    s.memory.add(X, y, "summer")
    # Winter reverses both slopes while keeping the two baseline rates.
    s.wake(np.tile(X, (4, 1)), np.tile(y[::-1], (4, 1)), "winter")
    gate = s.sleep()["chains"]["all"]
    assert gate["old"]["summer"]["candidate"] < 0
    assert not gate["accepted"]
    assert any("forgets summer" in reason for reason in gate["why"])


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


def test_memory_sample_does_not_always_leave_the_oldest_context_out():
    # A rehearsal sample smaller than the number of contexts must leave some
    # context out each night, but not always the oldest one -- the context
    # not seen for a while is the one rehearsal exists to keep. The remainder
    # row of an uneven split likewise must not always go to the newest.
    m = Memory(cap=100, hold_out=0.0, seed=0)
    for i, ctx in enumerate(["oldest", "middle", "newest"]):
        m.add(np.full((50, 1), float(i)), np.zeros(50), ctx)
    seen, extra = np.zeros(3, int), np.zeros(3, int)
    for _ in range(60):
        X, _ = m.sample(2)
        seen[np.unique(X[:, 0]).astype(int)] += 1
        X, _ = m.sample(10)
        vals, counts = np.unique(X[:, 0], return_counts=True)
        assert sorted(counts.tolist()) == [3, 3, 4]
        extra[int(vals[np.argmax(counts)])] += 1
    assert (seen > 0).all() and (extra > 0).all()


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
    # The shared chain's gate holds out each context's newest rows, so it sees
    # B's drifted held-out rows too and is refused as well.
    Xb = np.vstack([rows(300, 1, 4.0)[0], rows(100, 1, 0.0)[0]])
    yb = np.concatenate([rows(300, 1, 4.0)[1], rows(100, 1, 0.0)[1]])
    s.wake(Xb, yb, "B")
    s.wake(*rows(400, 0, 2.0), "A")
    rep = s.sleep()
    assert rep["chains"]["all"]["accepted"] is False
    assert rep["chains"]["B"]["accepted"] is False
    pt = np.array([[0.0, 1.0]])
    assert s.predict(pt, "B") == s.predict(pt, "never-seen") == s.predict(pt)


def test_refused_new_expert_gets_the_shared_update_accepted_the_same_night():
    # As above, but A gains so much tonight that the shared chain is accepted
    # while B's own expert is refused: B must start from tonight's shared
    # model, not last night's (which predicts about 0 for B).
    def rows(n, feat, coef):
        X = np.zeros((n, 2))
        X[:, feat] = np.tile([1.0, -1.0], n // 2)
        return X, coef * X[:, feat]

    s = Sleeper(RidgeHeads(1e-3), experts=True, prune_every=100, hold_out=0.0)
    s.wake(*rows(400, 0, 2.0), "A")
    s.sleep()
    early, late = rows(300, 1, 4.0), rows(100, 1, 0.0)
    s.wake(np.vstack([early[0], late[0]]), np.concatenate([early[1], late[1]]), "B")
    s.wake(*rows(1600, 0, 9.0), "A")
    rep = s.sleep()
    assert rep["chains"]["all"]["accepted"] is True
    assert rep["chains"]["B"]["accepted"] is False
    pt = np.array([[0.0, 1.0]])
    assert s.predict(pt, "B") == s.predict(pt)
    assert s.predict(pt, "B")[0] > 2.0        # the shared update was not thrown away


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


def test_shared_gate_holds_out_each_context_not_only_the_last_woken():
    # wake() is called once per context, so tonight's newest rows overall are
    # only the last context woken. The shared gate used to hold out just those,
    # so a candidate could regress on an earlier context's newest rows and
    # still be accepted. Here A's newest 100 rows are back at y=0 after 300
    # rows at y=20, and B (woken last) improves: holding out only B accepted
    # a candidate predicting ~14 for A's newest regime.
    s = Sleeper(RidgeHeads(1e-2), prune_every=100, hold_out=0.0)
    s.wake(np.ones((400, 1)), np.zeros(400), "B")
    s.sleep()
    s.wake(np.zeros((400, 1)), np.r_[np.full(300, 20.0), np.zeros(100)], "A")
    s.wake(np.ones((400, 1)), np.full(400, 5.0), "B")
    rep = s.sleep()
    assert rep["chains"]["all"]["accepted"] is False
    assert s.predict(np.array([[0.0]]))[0] == 0.0


def test_shared_gate_holds_out_singleton_contexts():
    # A context with a single row tonight used to contribute no held-out
    # row (the len(idx) >= 2 condition): its only row was trained on and
    # never gated, and a night where every context was a singleton yielded
    # no held-out rows and skipped tonight's gate entirely.
    s = Sleeper(RidgeHeads(1e-2), prune_every=100, hold_out=0.0)
    s.wake(np.ones((400, 1)), np.zeros(400), "B")
    s.sleep()
    s.wake(np.array([[0.0]]), np.array([0.0]), "A")          # singleton context
    s.wake(np.ones((400, 1)), np.full(400, 5.0), "B")
    rep = s.sleep()
    assert "recent" in rep["chains"]["all"]                  # tonight's gate ran
    # All singletons: one row trains, the rest are gated, gate still runs.
    s.wake(np.array([[0.0]]), np.array([0.0]), "A")
    s.wake(np.array([[1.0]]), np.array([5.0]), "B")
    rep = s.sleep()
    assert "recent" in rep["chains"]["all"]


def test_new_expert_on_a_prune_night_still_starts_from_the_shared_model():
    # Pruning shrinks a chain that exists. A context first seen on a prune
    # night has no expert chain yet -- it starts from the shared model -- so
    # it must not become a fresh fit on tonight's rows alone, discarding
    # shared knowledge tonight's rows do not show (here x0 is constant
    # tonight, so a fresh fit learns it as an intercept and gets x0 = -1
    # exactly backwards).
    s = Sleeper(RidgeHeads(1e-2), experts=True, prune_every=2, hold_out=0.0)
    X = np.zeros((400, 2))
    X[:, 0] = np.tile([1.0, -1.0], 200)
    s.wake(X, 2.0 * X[:, 0], "A")
    s.sleep()
    Xb = np.ones((400, 2))
    Xb[:, 1] = np.tile([1.0, -1.0], 200)
    s.wake(Xb, 2.0 + 3.0 * Xb[:, 1], "B")       # B first appears, on the prune night
    rep = s.sleep()["chains"]["B"]
    assert rep["mode"] == "consolidate" and rep["accepted"] is True
    assert s.predict(np.array([[-1.0, 0.0]]), "B")[0] == pytest.approx(-2.0, abs=0.1)


def test_max_size_still_prunes_a_supplied_model():
    # Skipping the scheduled prunes must not switch off the size limit.
    class Growing(RidgeHeads):
        def size(self, model):
            return 10
    rng = np.random.default_rng(0)
    learner = Growing(1e-2)
    X0 = rng.normal(size=(200, 2))
    s = Sleeper(learner, model=learner.fit(X0, X0[:, 0]), max_size=10)
    X = rng.normal(size=(200, 2))
    s.wake(X, X[:, 0], "winter")
    assert s.sleep()["chains"]["all"]["mode"] == "prune"


def test_prune_never_discards_a_supplied_model_memory_has_not_seen():
    # A supplied model= knows y = 3*x0, but memory only ever sees winter
    # rows with x0 = 0. On the default prune night (7) a fresh fit on memory
    # alone was accepted -- the gate's only old slice is winter, which the
    # fresh fit matches -- and the supplied knowledge was silently gone
    # (predict([1, 0]) went 2.97 -> -0.0004), against the module's
    # "not worse on ANY context's old slice (no forgetting)" promise: the
    # supplied knowledge has no old slice, so prune cannot prove it safe.
    rng = np.random.default_rng(0)
    learner = RidgeHeads(1e-2)
    X0 = rng.normal(size=(200, 2))
    s = Sleeper(learner, model=learner.fit(X0, 3.0 * X0[:, 0]))   # default prune_every=7
    assert s.predict(np.array([[1.0, 0.0]]))[0] == pytest.approx(3.0, abs=0.1)
    for night in range(7):
        X = rng.normal(size=(200, 2))
        X[:, 0] = 0.0
        s.wake(X, (2.2 if night == 6 else 2.0) * X[:, 1], "winter")
        rep = s.sleep()["chains"]["all"]
    assert rep["mode"] == "consolidate" and rep["accepted"] is True
    assert s.predict(np.array([[1.0, 0.0]]))[0] == pytest.approx(3.0, abs=0.1)
    assert s.predict(np.array([[0.0, 1.0]]))[0] == pytest.approx(2.0, abs=0.1)


def test_memory_fill_appends_in_one_batch_and_keeps_the_exact_reservoir(monkeypatch):
    # Filling the reservoir row by row recopied it on every row (O(cap^2) row
    # copies at the default cap). The batch append must keep exactly the
    # reservoir Algorithm R kept for this seed, replacement draws included.
    calls = 0
    real_concatenate = np.concatenate

    def counting_concatenate(arrays, *args, **kwargs):
        nonlocal calls
        calls += 1
        return real_concatenate(arrays, *args, **kwargs)

    rng = np.random.default_rng(7)
    X, y = rng.normal(size=(500, 3)), np.arange(500.0)
    m = Memory(cap=37, hold_out=0.0, seed=11)
    monkeypatch.setattr(sleep_mod.np, "concatenate", counting_concatenate)
    m.add(X[:250], y[:250], "summer")
    m.add(X[250:], y[250:], "summer")
    assert calls == 2                       # first add: one append for X, one for y; second add is already full, so none

    want_X, want_y, seen = X[:0].copy(), y[:0].copy(), 0
    ref_rng = np.random.default_rng(11)
    for start in (0, 250):                  # naive per-row Algorithm R, per add() batch
        # Memory.add draws the held-out split (rng.random(len(X))) before
        # _add runs, even at hold_out=0.0; replay it or the reference
        # replacement draws are offset from the real stream.
        ref_rng.random(250)
        for i in range(start, start + 250):
            seen += 1
            if len(want_X) < 37:
                want_X = real_concatenate([want_X, X[i:i + 1]])
                want_y = real_concatenate([want_y, y[i:i + 1]])
            else:
                j = int(ref_rng.integers(0, seen))
                if j < 37:
                    want_X[j], want_y[j] = X[i], y[i]
    got_X, got_y, got_seen = m.train["summer"]
    assert got_seen == seen == 500
    assert np.array_equal(got_X, want_X) and np.array_equal(got_y, want_y)


def test_long_term_forgetting_slice_is_not_trained_on():
    # memory.add() used to draw its held-out forgetting slice after _sleep_chain
    # had already fitted tonight's model on those rows, giving the current model
    # an in-sample score past the noise floor on memory.held and causing later
    # stationary nights and prunes to be refused for "forgetting" the same distribution.
    rng = np.random.default_rng(0)
    w_true = rng.normal(size=30)
    s = Sleeper(RidgeHeads(1e-2), prune_every=4, old_tol=0.02)
    reports = []
    for _ in range(4):
        X = rng.normal(size=(80, 30))
        y = X @ w_true + rng.normal(0, 0.5, 80)
        s.wake(X, y, "summer")
        reports.append(s.sleep()["chains"]["all"])
    # Night 1's fitted model must not achieve impossible below-noise-floor MSE on held-out summer rows,
    # and stationary nights from the same distribution must never fail the forgetting gate.
    assert reports[1]["old"]["summer"]["current"] < -0.15
    assert not any("forgets summer" in reason for rep in reports[1:] for reason in rep["why"])


def test_rows_trained_on_are_not_stored_as_the_forgetting_slice():
    # When every training row is drawn held (a one-row night at the default
    # hold_out, or hold_out=1 here so the draw is deterministic), the candidate
    # still trains on those rows. Storing them in memory.held afterwards made
    # the forgetting slice in-sample and left no train rows to rehearse from.
    rng = np.random.default_rng(0)
    X = rng.normal(size=(50, 3))
    y = X[:, 0]
    s = Sleeper(RidgeHeads(), hold_out=1.0)
    s.wake(X, y, "summer")
    s.sleep()
    assert s.memory.rows("summer") == 50          # trained on: train store, not held
    assert s.memory.old("summer") == (None, None)
    # Night 2 holds out the newest quarter for tonight's gate; those val rows
    # are not trained on, so they alone may join the forgetting slice.
    s.wake(X, y, "summer")
    s.sleep()
    held_X, _ = s.memory.old("summer")
    assert len(held_X) == 12
    assert s.memory.rows("summer") == 50 + 38


def test_experts_prune_on_their_own_night_count_under_cyclic_contexts():
    # Scheduling prunes by the global self.nights % prune_every == 0 meant any
    # expert whose context landed off multiples of prune_every (such as the odd
    # nights of an alternating two-context schedule at prune_every=2, or 6 of 7
    # day-of-week contexts at the default prune_every=7) never pruned and grew a
    # new head every time it slept.
    day = _world(seed=4)
    s = Sleeper(RidgeHeads(1e-2), experts=True, prune_every=2)
    modes = {"summer": [], "winter": []}
    for night in range(6):
        season = "summer" if night % 2 == 0 else "winter"
        s.wake(*day(season, 300), season)
        rep = s.sleep()["chains"][season]
        modes[season].append((rep["mode"], rep["size"]))

    # Both contexts sleep 3 nights each; each must prune on its own 2nd night
    # rather than summer growing to 3 heads without ever pruning.
    assert [m for m, _ in modes["summer"]] == ["first", "prune", "consolidate"]
    assert [m for m, _ in modes["winter"]] == ["consolidate", "prune", "consolidate"]
    assert RidgeHeads.size(s.chains[("expert", "summer")]) == 2
    assert RidgeHeads.size(s.chains[("expert", "winter")]) == 2
