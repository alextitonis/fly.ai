"""flybrain.stats: sign-flip test, Holm / BH, Wilson interval, paired stimulus-vs-blank runs.

Reference values are hand-computed or were computed once with statsmodels 0.15.0
(`multipletests(..., method="holm" | "fdr_bh")`, `proportion_confint(..., method="wilson")`) and are
hard-coded here: statsmodels is not a dependency.
"""
import os

import numpy as np
import pytest

from flybrain.stats import EXACT_MAX_N, bh, holm, paired_runs, settled, sign_flip, wilson


# ---------------------------------------------------------------- sign_flip

def test_sign_flip_n3_all_positive():
    # 8 sign patterns; only +++ and --- reach |sum| = 6
    r = sign_flip([1.0, 2.0, 3.0])
    assert r.p == 0.25 and r.p_min == 0.25 and r.n == 3 and r.exact
    assert r.mean == 2.0 and r.sd == 1.0


def test_sign_flip_hand_computed():
    # [2, 1, 1, 1]: only all-same-sign reaches |5| -> 2/16
    assert sign_flip([2, 1, 1, 1]).p == 2 / 16
    # [2, 1, 1, -1]: |sum| = 3; 2 +/- three ones gives 5,3,3,3,1,1,1,-1, mirrored for -2 -> 8 of 16 reach 3
    assert sign_flip([2, 1, 1, -1]).p == 0.5
    # [1, 2, -4]: every pattern has |sum| >= 1
    assert sign_flip([1, 2, -4]).p == 1.0
    # [3, 1, 1]: sums 5,3,3,1,-1,-3,-3,-5 -> 2 of 8 reach 5
    assert sign_flip([3, 1, 1]).p == 0.25


def test_sign_flip_symmetric_and_scale_free():
    d = np.array([0.3, -1.2, 2.5, 0.7, 1.1, -0.4, 0.9])
    assert sign_flip(d).p == sign_flip(-d).p == sign_flip(1000 * d).p


def test_sign_flip_minimum_p_at_16():
    r = sign_flip(np.ones(16))
    assert r.exact and r.p == 2 / 2 ** 16 == r.p_min and r.sd == 0.0


def test_sign_flip_zeros_and_small_n():
    r = sign_flip([1.0, 1.0, 1.0, 0.0])          # the zero carries no sign: same p as [1, 1, 1]
    assert r.p == 0.25 and r.p_min == 0.25 and r.n == 4 and r.mean == 0.75
    r = sign_flip(np.zeros(5))
    assert r.p == 1.0 and r.p_min == 1.0 and r.n == 5 and r.mean == 0.0
    r = sign_flip([])
    assert r.n == 0 and np.isnan(r.p) and np.isnan(r.mean) and np.isnan(r.sd) and np.isnan(r.p_min)
    r = sign_flip([3.0])
    assert r.n == 1 and r.p == 1.0 and r.p_min == 1.0 and r.mean == 3.0 and np.isnan(r.sd)
    r = sign_flip([1.0, np.nan, 2.0, 3.0])          # NaN (a missing seed) is dropped
    assert r.n == 3 and r.p == 0.25 and r.n_nonzero == 3
    with pytest.raises(ValueError):
        sign_flip([1.0, np.inf, 2.0])                # inf is a blow-up, not a value


def test_sign_flip_tiny_scale():
    # the tie tolerance is relative, so tiny differences (volts, currents) are tested like large ones
    assert sign_flip(np.full(16, 1e-10)).p == 2 / 2 ** 16
    assert sign_flip([2e-12, 1e-12, 1e-12, -1e-12]).p == 0.5
    r = sign_flip([1.0, 0.0, 0.0, 2.0])
    assert r.n == 4 and r.n_nonzero == 2 and r.p_min == 0.5


def test_sign_flip_ties_count_as_extreme():
    # 0.1 + 0.2 - 0.3 is not exactly 0 in floating point; the pattern that ties the observed sum must count
    assert sign_flip([0.1, 0.2, 0.3]).p == 0.25
    assert sign_flip([0.1, 0.2, -0.3, 0.6]).p == sign_flip([1, 2, -3, 6]).p


def test_sign_flip_monte_carlo_above_16():
    r = sign_flip(np.ones(20))
    assert not r.exact and r.n == 20 and r.p_min == 1 / 100_000
    assert r.p == 1 / 100_000                   # true p = 2/2**20: no drawn pattern beats it, so (0+1)/(n+1)
    a = sign_flip(np.arange(1.0, 30.0) - 12, n_perm=5000, seed=3)
    b = sign_flip(np.arange(1.0, 30.0) - 12, n_perm=5000, seed=3)
    assert a == b                               # seeded
    r = sign_flip(np.ones(20), n_perm=9)
    assert r.p == 0.1 and r.p_min == 0.1        # (k + 1) / (n_perm + 1) with k = 0


def test_sign_flip_monte_carlo_matches_exact():
    rng = np.random.default_rng(1)
    d = rng.normal(0.4, 1.0, EXACT_MAX_N + 1)
    bits = (np.arange(2 ** d.size)[:, None] >> np.arange(d.size)) & 1
    exact = np.mean(np.abs((1 - 2 * bits) @ d) >= abs(d.sum()) - 1e-9)
    mc = sign_flip(d, n_perm=200_000, seed=0)
    assert abs(mc.p - exact) < 4 * np.sqrt(exact * (1 - exact) / 200_000) + 1e-5


def test_sign_flip_bad_n_perm():
    with pytest.raises(ValueError):
        sign_flip(np.ones(20), n_perm=0)


# ---------------------------------------------------------------- holm / bh

# Benjamini & Hochberg (1995), section 4: 15 p-values; BH rejects 4 at q = 0.05, Holm 3
BH95 = [0.0001, 0.0004, 0.0019, 0.0095, 0.0201, 0.0278, 0.0298, 0.0344, 0.0459, 0.3240, 0.4262, 0.5719,
        0.6528, 0.7590, 1.0000]
BH95_HOLM = [0.0015, 0.0056, 0.0247, 0.114, 0.2211, 0.278, 0.278, 0.278, 0.3213, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
BH95_BH = [0.0015, 0.003, 0.0095, 0.035625, 0.0603, 0.063857142857, 0.063857142857, 0.0645, 0.0765, 0.486,
           0.581181818182, 0.714875, 0.753230769231, 0.813214285714, 1.0]
# unsorted, with ties
MIX = [0.04, 0.01, 0.03, 0.01, 0.20, 0.5, 0.005]
MIX_HOLM = [0.12, 0.06, 0.12, 0.06, 0.4, 0.5, 0.035]
MIX_BH = [0.056, 0.023333333333, 0.0525, 0.023333333333, 0.233333333333, 0.5, 0.023333333333]


def test_holm_bh_textbook_and_statsmodels():
    assert np.allclose(holm(BH95), BH95_HOLM, atol=1e-11)
    assert np.allclose(bh(BH95), BH95_BH, atol=1e-11)
    assert (holm(BH95) < 0.05).sum() == 3 and (bh(BH95) < 0.05).sum() == 4
    assert np.allclose(holm(MIX), MIX_HOLM, atol=1e-11)
    assert np.allclose(bh(MIX), MIX_BH, atol=1e-11)


def test_holm_hand_computed():
    # sorted 0.01, 0.02, 0.04 -> 3*0.01, max(0.03, 2*0.02), max(0.04, 1*0.04); returned in input order
    assert np.allclose(holm([0.04, 0.01, 0.02]), [0.04, 0.03, 0.04])
    # BH: 0.04*3/3, 0.02*3/2 = 0.03, 0.01*3/1 = 0.03 -> min from the top
    assert np.allclose(bh([0.04, 0.01, 0.02]), [0.04, 0.03, 0.03])


@pytest.mark.parametrize("adjust", [holm, bh])
def test_adjust_properties(adjust):
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 200) ** 3
    a = adjust(p)
    assert a.shape == p.shape and np.all(a >= p) and np.all(a <= 1)
    o = np.argsort(p)
    assert np.all(np.diff(a[o]) >= -1e-15)              # monotone in the raw p
    assert np.all(adjust([0.9, 0.95, 1.0]) == 1.0) or adjust is bh
    assert adjust([0.3])[0] == 0.3                       # one test: unchanged
    assert adjust([]).shape == (0,)


def test_bh_leaves_the_largest_p_unchanged():
    # q of the largest p is p itself, so equal p-values keep their value and q is never below p.
    assert np.all(bh([0.05] * 3) <= 0.05)
    for m in range(1, 40):
        for p in np.arange(1, 100) / 100:
            assert np.all(bh([p] * m) == p), (m, p)


@pytest.mark.parametrize("adjust", [holm, bh])
def test_adjust_nan_safe(adjust):
    p = [0.04, np.nan, 0.01, 0.03, np.nan]
    a = adjust(p)
    assert np.isnan(a[1]) and np.isnan(a[4])
    assert np.allclose(a[[0, 2, 3]], adjust([0.04, 0.01, 0.03]))     # NaNs don't count towards m
    assert np.all(np.isnan(adjust([np.nan, np.nan])))
    with pytest.raises(ValueError):
        adjust([0.5, 1.5])


def test_holm_caps_at_one():
    assert np.all(holm([0.5, 0.6, 0.7]) == 1.0)


# ---------------------------------------------------------------- wilson

def test_wilson_known_intervals():
    # statsmodels uses z = norm.ppf(0.975) = 1.959963984540054
    z = 1.959963984540054
    for k, n, ref in [(81, 263, (0.255288519878, 0.366209576983)), (15, 148, (0.062386399531, 0.160487241723)),
                      (0, 20, (0.0, 0.161125158053)), (1, 29, (0.006113214293, 0.171755218793)),
                      (29, 29, (0.8830302015, 1.0))]:
        assert np.allclose(wilson(k, n, z=z), ref, atol=1e-10), (k, n)
    # Newcombe (1998), Stat Med 17:857, table I (Wilson score method, z = 1.96), to 4 decimals
    for k, n, ref in [(81, 263, (0.2553, 0.3662)), (15, 148, (0.0624, 0.1605)), (0, 20, (0.0, 0.1611)),
                      (1, 29, (0.0061, 0.1718))]:
        assert np.round(wilson(k, n), 4).tolist() == list(ref), (k, n)


def test_wilson_edges_and_arrays():
    assert wilson(0, 32)[0] == 0.0 and wilson(32, 32)[1] == 1.0
    assert all(np.isnan(wilson(0, 0)))
    lo, hi = wilson(np.array([0, 5, 10]), 10)
    assert lo.shape == (3,) and np.all(lo <= np.array([0, 0.5, 1.0])) and np.all(hi >= np.array([0, 0.5, 1.0]))
    assert np.allclose(wilson(np.array([81, 15]), np.array([263, 148]))[0], [0.255288519878, 0.062386399531])
    with pytest.raises(ValueError):
        wilson(5, 4)
    with pytest.raises(ValueError):
        wilson(1, 4, z=0)


def test_settled_rule():
    # |last - first| <= max(0.25 Hz, 20% of the mean)
    assert settled(1.0, 1.2, 1.1) and not settled(1.0, 1.3, 1.1)
    assert settled(10.0, 11.9, 10.0) and not settled(10.0, 12.1, 10.0)


# ---------------------------------------------------------------- paired_runs

def _state(b):
    return (b.v.copy(), b.fired.copy(), b.steps, b.rng.bit_generator.state)


def _same_state(a, b):
    return np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]) and a[2] == b[2] and a[3] == b[3]


def test_paired_runs_empty_stimulus_equals_blank(make_brain):
    brain = make_brain(batch=4)
    for _ in range(7):
        brain.step()
    before = _state(brain)
    r = paired_runs(brain, [], [], seeds=range(6), steps=30, settle_s=0.4)
    assert r.stim.shape == r.blank.shape == (6, brain.n) and r.settled.shape == (6,)
    assert np.array_equal(r.stim, r.blank) and not r.delta.any()
    assert r.blank.sum() > 0                                 # the fixture's noise makes cells fire
    assert r.settle_steps == 20 and r.steps == 30
    assert _same_state(before, _state(brain))                # state restored
    assert all(sign_flip(r.delta[:, j]).p == 1.0 for j in range(3))


def test_paired_runs_equal_spike_totals_are_a_tie(make_brain):
    from conftest import A
    brain = make_brain(batch=4, noise=False)
    # The same four doses, handed to the flies in a different order: A fires equally often in total.
    dose, reordered = [1.0, 0.5, 0.3, 0.2], [1.0, 0.2, 0.5, 0.3]
    r = paired_runs(brain, [([A], dose)], [([A], reordered)], seeds=range(6), steps=150, settle_s=0.0, cells=[A])
    assert np.all(r.stim > 0)
    assert not r.delta.any()
    s = sign_flip(r.delta[:, 0])
    assert s.p == 1.0 and s.n_nonzero == 0


def test_paired_runs_stimulus_drives_target(make_brain):
    from conftest import A, B
    brain = make_brain(batch=2)
    r = paired_runs(brain, [([A], 1.0)], [], seeds=range(5), steps=20, settle_s=0.2, cells=[A, B])
    assert r.cells.tolist() == [A, B]
    hz = 1 / brain.dt
    assert np.allclose(r.stim[:, 0], hz)                      # injected cell fires every step: 50 Hz
    assert np.all(r.delta[:, 1] > 0)                          # A -> B fires B the next step
    assert sign_flip(r.delta[:, 1]).p == 2 / 2 ** 5


def test_paired_runs_matches_manual_reset(make_brain):
    """Seed by seed, the stimulus run equals reset(seed) + settle + stimulus done by hand (batch= flies)."""
    from conftest import A
    brain = make_brain(batch=3)
    r = paired_runs(brain, [([A], 1.0)], [], seeds=[11], steps=15, settle_s=0.1)
    brain.reset(11)
    for _ in range(5):
        brain.step()
    counts = np.zeros((brain.n, 3))
    for _ in range(15):
        for k, f in enumerate(brain.step(inject=[([A], 1.0)])):
            counts[f, k] += 1
    assert np.allclose(r.stim[0], (counts / (15 * brain.dt)).mean(axis=1))


def test_paired_runs_blank_unaffected_by_stimulus(make_brain):
    """With a real stimulus, the blank still equals a blank run on its own: the stimulus leaves no trace."""
    from conftest import A
    brain = make_brain(batch=3)
    with_stim = paired_runs(brain, [([A], 1.0)], [], seeds=[2, 5], steps=12, settle_s=0.2)
    alone = paired_runs(brain, [], [], seeds=[2, 5], steps=12, settle_s=0.2)
    assert np.array_equal(with_stim.blank, alone.blank) and np.array_equal(with_stim.settled, alone.settled)
    assert not np.array_equal(with_stim.stim, with_stim.blank)


def test_paired_runs_batch1_and_bad_args(make_brain):
    brain = make_brain(batch=1)
    r = paired_runs(brain, [], [], seeds=[0, 1], steps=9, settle_s=0.0)
    assert np.array_equal(r.stim, r.blank) and r.settle_steps == 0
    with pytest.raises(ValueError):
        paired_runs(brain, [], [], seeds=[0], steps=2)
    with pytest.raises(ValueError):
        paired_runs(brain, [], [], seeds=[0], steps=9, settle_s=-1)
    with pytest.raises(ValueError):
        paired_runs(brain, [], [], seeds=[0], steps=9, cells=[])


def test_paired_runs_duplicate_cells_keep_true_rates_and_settled(make_brain):
    from conftest import A, B
    brain = make_brain(batch=2)
    uniq = paired_runs(brain, [([A], 1.0)], [], seeds=[0, 1], steps=20, settle_s=0.2, cells=[A, B])
    dup = paired_runs(brain, [([A], 1.0)], [], seeds=[0, 1], steps=20, settle_s=0.2, cells=[A, B, A])
    assert dup.cells.tolist() == [A, B, A]
    assert np.array_equal(dup.stim[:, 0], uniq.stim[:, 0])
    assert np.array_equal(dup.stim[:, 2], uniq.stim[:, 0])
    assert np.array_equal(dup.stim[:, 1], uniq.stim[:, 1])
    assert np.array_equal(dup.blank[:, 0], uniq.blank[:, 0])
    assert np.array_equal(dup.blank[:, 2], uniq.blank[:, 0])
    assert np.array_equal(dup.settled, uniq.settled)


def test_paired_runs_empty_stimulus_malecns():
    """Same check on the real MaleCNS brain (skipped when it isn't downloaded). About 20 s on CPU."""
    from flybrain.data import DATA, has_data
    data = os.environ.get("FLY_DATA") or DATA
    if not has_data(data):
        pytest.skip("MaleCNS brain data not downloaded (run `flybrain download`)")
    from flybrain import FlyBrain
    brain = FlyBrain(data=data, batch=2, device="cpu")
    mdn = brain.cells(["MDN"])
    r = paired_runs(brain, [], [], seeds=[0, 1], steps=15, settle_s=0.2)
    assert np.array_equal(r.stim, r.blank) and r.blank.mean() > 0
    r = paired_runs(brain, [(mdn, 1.0)], [], seeds=[0, 1], steps=15, settle_s=0.2, cells=mdn)
    # injected at 1.0 V the MDNs fire (almost) every step; their inhibitory inputs can still cost a spike
    assert np.all(r.stim >= 0.9 / brain.dt) and np.all(r.delta > 0)


def test_paired_runs_boolean_mask_cells_read_the_masked_neurons(make_brain):
    from conftest import A, B
    brain = make_brain(batch=2)
    mask = np.zeros(brain.n, bool)
    mask[[A, B]] = True
    by_mask = paired_runs(brain, [([A], 1.0)], [], seeds=[0, 1], steps=20, settle_s=0.2, cells=mask)
    by_idx = paired_runs(brain, [([A], 1.0)], [], seeds=[0, 1], steps=20, settle_s=0.2, cells=[A, B])
    assert by_mask.cells.tolist() == [A, B]
    assert np.array_equal(by_mask.stim, by_idx.stim)
    assert np.array_equal(by_mask.blank, by_idx.blank)
    with pytest.raises(ValueError):
        paired_runs(brain, [], [], seeds=[0], steps=9, cells=np.array([True, False]))


def test_paired_runs_settled_flag_checks_the_blank_readout_cells(make_brain):
    # The settled flag is the #103 rule on the BLANK run, whole brain and
    # (when cells are given) the read-out cells. Here the blank drives the
    # filler neurons every step, so the whole-brain rate is flat, while A
    # only starts firing late in the short run: with cells=[A] the run is
    # not settled, without cells it is. A constant blank settles either way,
    # even though the stimulus differs from it.
    from conftest import A
    fillers = list(range(22, 60))
    blank = [(fillers, 1.0), ([A], 0.1)]
    brain = make_brain(noise=False, batch=2)
    r = paired_runs(brain, [([A], 1.0)], blank, seeds=[0], steps=9, settle_s=0.0, cells=[A])
    assert r.settled.tolist() == [False]
    brain = make_brain(noise=False, batch=2)
    r_all = paired_runs(brain, [([A], 1.0)], blank, seeds=[0], steps=9, settle_s=0.0)
    assert r_all.settled.tolist() == [True]
    brain = make_brain(noise=False, batch=2)
    r_const = paired_runs(brain, [], [([A], 1.0)], seeds=[0], steps=30, settle_s=0.0, cells=[A])
    assert r_const.settled.tolist() == [True]
