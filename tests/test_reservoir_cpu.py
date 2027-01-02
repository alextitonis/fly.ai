"""pytest tests/test_reservoir_cpu.py -- flybrain.reservoir (Trace, run, Readout, auc, folds) on CPU."""
import io

import numpy as np
import pytest

from conftest import A, B, DNP01, LC4, SENS
from flybrain import Readout, Trace, auc, folds, run


# ---- Trace ---------------------------------------------------------------------------------

def test_trace_counts_only_its_population_and_decays(make_brain):
    brain = make_brain()
    tr = Trace(brain, idx=np.array([A, B]), tau=0.1)
    f = tr.observe(np.array([A, SENS]))           # SENS is outside the population
    assert f.tolist() == [1.0, 0.0]
    f = tr.observe(np.array([], np.int64))
    assert f[0] == pytest.approx(np.exp(-brain.dt / 0.1)) and f[1] == 0.0
    tr.reset()
    assert not tr.features().any()


def test_trace_picks_population_by_types_side_and_group(make_brain):
    brain = make_brain()
    assert set(Trace(brain, types=["LC4"], side="R").idx) == set(LC4["R"])
    assert Trace(brain, group="escape_L").idx.tolist() == [DNP01["L"]]
    with pytest.raises(ValueError):
        Trace(brain, types=["LC4"], idx=np.array([0]))


def test_trace_boolean_mask_selects_the_masked_neurons(make_brain):
    brain = make_brain()
    mask = np.zeros(brain.n, bool)
    mask[[A, B]] = True
    tr = Trace(brain, idx=mask)
    assert tr.idx.tolist() == [A, B]
    assert tr.observe(np.array([A, SENS])).tolist() == [1.0, 0.0]
    with pytest.raises(ValueError):
        Trace(brain, idx=np.array([True, False]))


def test_trace_refuses_an_empty_population(make_brain):
    brain = make_brain()
    with pytest.raises(ValueError, match="empty neuron population"):
        Trace(brain, types=["DNp1"])          # typo: the type is "DNp01"
    with pytest.raises(ValueError, match="empty neuron population"):
        Trace(brain, idx=np.array([], np.int64))
    with pytest.raises(ValueError, match="empty neuron population"):
        Trace(brain, idx=np.zeros(brain.n, bool))
    with pytest.raises(ValueError, match="empty neuron population"):
        Trace(brain, types=[])
    brain.groups["empty"] = np.array([], np.int64)
    with pytest.raises(ValueError, match="empty neuron population"):
        Trace(brain, group="empty")


def test_trace_batch_mean_and_per_fly(make_brain):
    brain = make_brain(batch=2)
    fired = [np.array([A]), np.array([], np.int64)]
    assert Trace(brain, idx=np.array([A])).observe(fired).tolist() == [0.5]
    assert Trace(brain, idx=np.array([A]), aggregate="batch").observe(fired).tolist() == [[1.0, 0.0]]


# ---- run -----------------------------------------------------------------------------------

def test_run_records_the_stimulus_and_its_downstream_effect(make_brain):
    brain = make_brain(noise=False)
    act = run(brain, 4, encode=lambda t: [([A], 1.5)] if t == 0 else [],
              trace=Trace(brain, idx=np.array([A, B])))
    assert act.shape == (4, 2)
    assert act[0].tolist() == [1.0, 0.0]          # A fires on step 0
    assert act[1, 1] == 1.0                       # B one step later
    assert act[3, 0] < act[1, 0] < act[0, 0]      # and the trace decays


def test_brain_as_reservoir_recovers_which_side_was_stimulated(make_brain):
    """End to end: stimulate left or right LC4 for a few steps, read the DNp01 trace,
    and a logistic readout learns the side on held-out trials."""
    brain = make_brain()
    rng = np.random.default_rng(0)
    X, y = [], []
    for trial in range(40):
        side = "LR"[trial % 2]
        brain.reset(int(rng.integers(1 << 30)))
        act = run(brain, 6, encode=lambda t: [(LC4[side], 1.5)] if t < 3 else [],
                  trace=Trace(brain, types=["DNp01"]))
        X.append(act[-1]); y.append(int(side == "R"))
    X, y = np.array(X), np.array(y)
    r = Readout.fit(X[:30], y[:30], kind="logistic", components=(None,), lambdas=(1e-2,))
    assert auc(y[30:], r.predict(X[30:])) == 1.0


# ---- Readout -------------------------------------------------------------------------------

def _labelled(n=400, d=30, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, d))
    w = np.zeros(d); w[:3] = [2.0, -1.5, 1.0]
    return X, X @ w, rng


def test_logistic_readout_recovers_a_known_label():
    X, score, rng = _labelled()
    y = (score + rng.normal(0, 0.3, len(score)) > 0).astype(int)
    r = Readout.fit(X[:300], y[:300], kind="logistic")
    assert r.cv_score > 0.9
    assert auc(y[300:], r.predict(X[300:])) > 0.9


def test_logistic_readout_on_noise_scores_chance():
    X, _, rng = _labelled()
    y = rng.integers(0, 2, len(X))
    r = Readout.fit(X[:300], y[:300], kind="logistic")
    assert 0.35 < auc(y[300:], r.predict(X[300:])) < 0.65


def test_ridge_readout_recovers_a_linear_target_and_multi_output():
    X, score, _ = _labelled()
    r = Readout.fit(X[:300], score[:300], kind="ridge", components=(None,), lambdas=(1e-4,))
    assert np.corrcoef(r.predict(X[300:]), score[300:])[0, 1] > 0.99
    Y = np.column_stack([score, -2 * score])
    r2 = Readout.fit(X[:300], Y[:300], kind="ridge", components=(None,), lambdas=(1e-4,))
    pred = r2.predict(X[300:])
    assert pred.shape == (100, 2)
    assert np.allclose(pred[:, 1], -2 * pred[:, 0], atol=1e-6 + 1e-3 * np.abs(pred).max())


def test_readout_single_sample_matches_batch():
    X, score, _ = _labelled()
    r = Readout.fit(X, (score > 0).astype(int), kind="logistic", components=(5,), lambdas=(0.1,))
    assert r.predict(X[7]) == pytest.approx(r.predict(X[:10])[7])
    assert 0.0 <= r.predict(X[7]) <= 1.0


@pytest.mark.parametrize("kind,components", [("logistic", 5), ("ridge", None)])
def test_readout_save_load_round_trip(tmp_path, kind, components):
    X, score, _ = _labelled()
    y = (score > 0).astype(int) if kind == "logistic" else score
    r = Readout.fit(X, y, kind=kind, components=(components,), lambdas=(0.1,))
    r.save(tmp_path / "readout.npz")
    back = Readout.load(tmp_path / "readout.npz")
    assert (back.kind, back.components, back.lam) == (kind, components, 0.1)
    assert back.cv_score == pytest.approx(r.cv_score)
    assert np.allclose(back.predict(X), r.predict(X))


def test_readout_components_reports_the_pcs_that_exist(tmp_path):
    X, score, _ = _labelled(n=40, d=3)
    y = (score > 0).astype(int)
    r = Readout.fit(X, y, kind="logistic", components=(60,), lambdas=(0.1,))
    assert r.basis[1].shape == (3, 3)
    assert r.components == 3
    r.save(tmp_path / "readout.npz")
    assert Readout.load(tmp_path / "readout.npz").components == 3


def test_readout_basis_has_no_null_principal_component():
    # Centred activity from n trials has rank at most n - 1, however many
    # neurons were read out. Asking for more components than that used to add
    # a null direction: its training scale is ~0, so standardising by
    # sd + 1e-6 projected new trials to ~1e6 along it and the fitted weight
    # on that noise saturated every prediction.
    rng = np.random.default_rng(0)
    X = rng.normal(size=(10, 50))
    y = (X[:, 0] > 0).astype(float)
    r = Readout.fit(X, y, kind="logistic", components=(60,), lambdas=(0.1,))
    assert r.basis[1].shape == (50, 9)
    assert r.components == 9
    assert np.all(r.basis[2] > 1e-3)
    X_new = rng.normal(size=(5, 50))
    assert np.all(np.isfinite(r.predict(X_new)))

    # Repeated trials lower the rank further: 5 distinct rows, each twice.
    X_dup = np.repeat(rng.normal(size=(5, 20)), 2, axis=0)
    r_dup = Readout.fit(X_dup, np.arange(10) % 2, kind="logistic",
                        components=(60,), lambdas=(0.1,))
    assert r_dup.basis[1].shape == (20, 4)
    assert r_dup.components == 4


def test_readout_basis_has_no_null_principal_component_in_float32():
    # Trace.features() and flybrain.run() return float32 activity, so SVD's
    # singular values s have float32 noise (~1e-7 * s[0]) on null directions.
    # Thresholding with float64 eps kept those null PCs and blew up predictions.
    rng = np.random.default_rng(0)
    X = rng.normal(size=(30, 60)).astype(np.float32)
    y = (2.0 * X[:, 0] - 1.5 * X[:, 1]).astype(np.float32)
    r = Readout.fit(X, y, kind="ridge", components=(60,), lambdas=(0.1,))
    assert r.basis[1].shape == (60, 29)
    assert r.components == 29
    assert np.all(r.basis[2] > 1e-3)
    X_new = rng.normal(size=(10, 60)).astype(np.float32)
    y_new = 2.0 * X_new[:, 0] - 1.5 * X_new[:, 1]
    assert np.mean((r.predict(X_new) - y_new) ** 2) < 20.0

    X_dup = np.repeat(rng.normal(size=(5, 20)).astype(np.float32), 2, axis=0)
    r_dup = Readout.fit(X_dup, np.arange(10) % 2, kind="logistic",
                        components=(60,), lambdas=(0.1,))
    assert r_dup.basis[1].shape == (20, 4)
    assert r_dup.components == 4


def test_steady_float32_neurons_add_no_principal_component():
    # A float32 mean over many equal values drifts by ~1e-6. Left in X - mu, it made one extra
    # component with no spread, and one new spike in a steady neuron moved it by ~1e5 sd.
    from flybrain.reservoir import bases_for, project
    X = np.full((200, 51), 0.1, np.float32)
    X[:, 0] = np.tile([0.0, 0.1], 100)
    basis = bases_for(X, [5])[5]
    assert basis[1].shape == (51, 1)
    new = X[:1].copy()
    new[0, 1] += 1.0
    assert np.abs(project(basis, new)).max() < 10


def test_steady_float32_neurons_add_no_standardised_column():
    # The no-PCA basis (components=None) standardises every column. A steady neuron's column
    # varies only at float32 rounding level, so dividing by sd + 1e-6 projected one new spike
    # in it to 1e6 -- the same blow-up the null-PC drop above prevents for k >= 1, through the
    # other basis. Steady columns are zeroed instead; varying columns still standardise.
    from flybrain.reservoir import bases_for, project
    X = np.full((200, 51), 0.1, np.float32)
    X[:, 0] = np.tile([0.0, 0.1], 100)
    basis = bases_for(X, [None])[None]
    new = X[:1].copy()
    new[0, 1] += 1.0
    projected = project(basis, new)
    assert projected[0, 1] == 0.0
    assert np.abs(projected).max() < 10
    assert project(basis, X)[:, 0].std() == pytest.approx(1.0, rel=1e-3)

    # Near-steady is enough: ulp-level variation that happens to track the label fitted a
    # weight of ~0.42 on the rounding noise, and one real spike then predicted ~380,000
    # instead of a value near the 0/1 labels.
    rng = np.random.default_rng(0)
    y = np.tile([0.0, 1.0], 100)
    X_near = np.column_stack([rng.normal(size=len(y)), 0.1 + 1e-7 * (2 * y - 1)]).astype(np.float32)
    r = Readout.fit(X_near, y, kind="ridge", components=(None,), lambdas=(0.1,))
    assert abs(r.predict(np.array([0.0, 1.1], np.float32))) < 10


def test_readout_save_load_round_trip_without_suffix(tmp_path):
    # save() goes through np.savez, which appends .npz to a bare path, so a
    # readout saved to "readout" lives at "readout.npz" — load() with the
    # same bare path used to die with FileNotFoundError instead of finding it.
    X, score, _ = _labelled()
    r = Readout.fit(X, score, kind="ridge", components=(None,), lambdas=(0.1,))
    r.save(tmp_path / "readout")
    assert (tmp_path / "readout.npz").exists()
    back = Readout.load(tmp_path / "readout")
    assert np.allclose(back.predict(X), r.predict(X))


def test_readout_save_load_round_trip_with_dotted_name(tmp_path):
    # save() appends .npz after the whole dotted name: "readout.v2" lives at
    # "readout.v2.npz". load() used to load the literal path, so it looked
    # for "readout.v2" and died FileNotFoundError.
    X, score, _ = _labelled()
    r = Readout.fit(X, score, kind="ridge", components=(None,), lambdas=(0.1,))
    r.save(tmp_path / "readout.v2")
    assert (tmp_path / "readout.v2.npz").exists()
    back = Readout.load(tmp_path / "readout.v2")
    assert np.allclose(back.predict(X), r.predict(X))


def test_readout_save_load_round_trip_bytesio():
    # save() writes through np.savez, which accepts a file object, and
    # np.load reads one back — load() must not force the argument through
    # Path(), which rejects file objects with TypeError.
    X, score, _ = _labelled()
    r = Readout.fit(X, score, kind="ridge", components=(None,), lambdas=(0.1,))
    buf = io.BytesIO()
    r.save(buf)
    buf.seek(0)
    back = Readout.load(buf)
    assert np.allclose(back.predict(X), r.predict(X))


@pytest.mark.parametrize("kind", ["ridge", "logistic"])
def test_readout_refuses_zero_column_activity(kind):
    with pytest.raises(ValueError, match="no feature columns"):
        Readout.fit(np.zeros((10, 0)), np.arange(10) % 2, kind=kind)


@pytest.mark.parametrize("kind", ["ridge", "logistic"])
def test_readout_refuses_zero_row_activity(kind):
    with pytest.raises(ValueError, match="no samples"):
        Readout.fit(np.zeros((0, 3)), np.zeros(0), kind=kind)


def test_readout_rejects_unknown_kind():
    with pytest.raises(ValueError):
        Readout.fit(np.zeros((10, 2)), np.zeros(10), kind="svm")


# ---- auc, folds ----------------------------------------------------------------------------

def test_auc():
    y = np.array([0, 0, 1, 1])
    assert auc(y, np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    assert auc(y, np.array([0.9, 0.8, 0.2, 0.1])) == 0.0
    assert auc(y, np.array([0.1, 0.8, 0.2, 0.9])) == 0.75

    assert np.isnan(auc(np.ones(4), np.arange(4.0)))
    # tied scores share the average rank: a constant score is chance, not perfect
    assert auc(np.array([0, 1]), np.array([0.5, 0.5])) == 0.5
    assert auc(np.array([1, 0]), np.array([0.5, 0.5])) == 0.5
    assert auc(y, np.array([0.1, 0.5, 0.5, 0.9])) == 0.875
    assert auc(y, np.array([0.5, 0.5, 0.5, 0.5])) == 0.5


def test_kfold_tests_every_sample_once_and_never_leaks():
    seen = []
    for train, test in folds(23, k=5):
        assert not set(train) & set(test)
        assert len(train) + len(test) == 23
        seen += test.tolist()
    assert sorted(seen) == list(range(23))


def test_group_folds_hold_out_whole_groups():
    groups = np.array(["a", "a", "b", "c", "c", "c"])
    splits = list(folds(len(groups), groups=groups))
    assert len(splits) == 3
    for train, test in splits:
        assert len(set(groups[test])) == 1
        assert not set(groups[train]) & set(groups[test])
    assert list(folds(3, groups=np.array(["x", "x", "x"]))) == []    # one group: nothing to train on


def test_group_folds_refuse_a_label_count_that_is_not_the_sample_count():
    # folds() ignored n when groups were given, so Readout.fit with fewer group
    # labels than samples cross-validated on a silent subset and still refit on
    # all of X, reporting a cv_score for data the CV never saw.
    with pytest.raises(ValueError, match="groups has 20 labels for 30 samples"):
        list(folds(30, groups=np.array([0] * 10 + [1] * 10)))
    rng = np.random.default_rng(0)
    X = rng.normal(size=(30, 4))
    y = (X[:, 0] > 0).astype(float)
    with pytest.raises(ValueError, match="groups has 20 labels for 30 samples"):
        Readout.fit(X, y, kind="logistic", groups=np.array([0] * 10 + [1] * 10))


def test_trace_duplicate_idx_entries_both_track_the_neuron(make_brain):
    brain = make_brain()
    tr = Trace(brain, idx=np.array([A, B, A]))
    assert tr.observe(np.array([A])).tolist() == [1.0, 0.0, 1.0]
    f = tr.observe(np.array([], np.int64))
    assert f[0] == f[2] == pytest.approx(np.exp(-brain.dt / 0.1)) and f[1] == 0.0
    trb = Trace(brain, idx=np.array([A, A]), aggregate="batch")
    assert trb.observe([np.array([A])]).tolist() == [[1.0], [1.0]]


def test_grouped_logistic_cv_scores_episodes_with_one_label_each():
    # One group per episode and the label constant within an episode (e.g. the
    # episode's outcome): every held-out fold is single-class, so a per-fold
    # AUC is undefined. The pooled out-of-fold score must still be computed --
    # before, every fold was skipped, cv_score stayed -inf, and the first grid
    # point was picked without any cross-validation.
    rng = np.random.default_rng(0)
    groups = np.repeat(np.arange(20), 25)
    y = np.repeat(rng.integers(0, 2, 20), 25)
    X = rng.normal(size=(500, 10))
    X[:, 0] += 3 * y
    r = Readout.fit(X, y, kind="logistic", groups=groups)
    assert np.isfinite(r.cv_score) and r.cv_score > 0.9


def test_readout_fit_raises_when_cross_validation_cannot_score():
    # One group leaves nothing to train on in any fold: picking a grid point
    # anyway would be a silent guess, so fit refuses instead.
    rng = np.random.default_rng(0)
    X = rng.normal(size=(50, 4))
    y = rng.integers(0, 2, 50)
    with pytest.raises(ValueError, match="cross-validation produced no score"):
        Readout.fit(X, y, kind="logistic", groups=np.zeros(50, dtype=int))


def test_grouped_logistic_cv_removes_leave_one_out_prior_shift():
    # Holding out a positive episode leaves fewer positives than negatives in
    # the training fold (b < 0); holding out a negative episode leaves more
    # positives than negatives (b > 0). Pooling raw fold posteriors therefore
    # ranked strongly regularised models backwards (cv_score = 0 even on a
    # clean separator, and ~0.3 on chance) and forced Readout.fit away from
    # strong regularisation on noisy high-dimensional activity.
    groups = np.repeat(np.arange(20), 25)
    y = np.repeat(np.array([0] * 10 + [1] * 10), 25)
    X_clean = np.zeros((500, 4))
    X_clean[:, 0] = 0.5 * (2 * y - 1)
    r_clean = Readout.fit(X_clean, y, kind="logistic", groups=groups, components=(4,), lambdas=(10.0,))
    assert r_clean.cv_score == 1.0

    rng = np.random.default_rng(0)
    g8 = np.repeat(np.arange(8), 20)
    y8 = np.repeat(np.array([0] * 4 + [1] * 4), 20)
    X_noisy = rng.normal(size=(160, 60))
    X_noisy[:, 0] += 0.6 * (2 * y8 - 1)
    r_reg = Readout.fit(X_noisy, y8, kind="logistic", groups=g8, components=(20,), lambdas=(10.0,))
    assert r_reg.cv_score > 0.7
    r_grid = Readout.fit(X_noisy, y8, kind="logistic", groups=g8)
    assert r_grid.lam >= 1.0


def test_trace_observe_refuses_the_wrong_number_of_flies(make_brain):
    # A bare spike array on a batch=2 brain used to update only fly 0 while
    # fly 1 silently decayed; three lists crashed on the trace axis. Refuse
    # before decaying, so a refused observe leaves the trace untouched.
    brain = make_brain(batch=2)
    tr = Trace(brain, idx=np.array([A]), aggregate="batch")
    assert tr.observe([np.array([A]), np.array([], np.int64)]).tolist() == [[1.0, 0.0]]
    for bad in (np.array([A]), [np.array([A])] * 3):
        with pytest.raises(ValueError, match="expected spike indices for 2 flies"):
            tr.observe(bad)
    assert tr.features().tolist() == [[1.0, 0.0]]
    single = Trace(make_brain(), idx=np.array([A]))
    with pytest.raises(ValueError, match="expected spike indices for 1 fly"):
        single.observe([np.array([A]), np.array([A])])
