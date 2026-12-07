"""Tests for flybrain.stats: sign_flip, holm, bh, wilson, paired_runs."""
from __future__ import annotations

import numpy as np
import pytest

from flybrain.stats import SignFlipResult, bh, holm, paired_runs, sign_flip, wilson


class _FakeBrain:
    """Minimal deterministic FlyBrain stand-in for fast unit testing."""

    def __init__(self, n: int = 12, batch: int = 4, dt: float = 0.02):
        self.n = n
        self.batch = batch
        self.dt = dt
        self.reset(0)

    def reset(self, seed: int = 0) -> None:
        self.rng = np.random.default_rng(seed)

    def step(self, inject=()):
        noise = self.rng.random((self.n, self.batch))
        v = (noise > 0.85).astype(np.float32)
        for idx, amt in inject:
            v[np.asarray(idx)] += float(amt)
        fired = [np.flatnonzero(v[:, b] >= 1.0) for b in range(self.batch)]
        return fired[0] if self.batch == 1 else fired


def test_sign_flip_exact_known_values():
    # n = 6 all-positive: only (+,+,+,+,+,+) and (-,-,-,-,-,-) reach |mean| => p = 2/64 = 1/32
    res = sign_flip([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    assert isinstance(res, SignFlipResult)
    assert res.exact is True
    assert res.n == 6
    assert res.mean == pytest.approx(3.5)
    assert res.sd == pytest.approx(np.std([1, 2, 3, 4, 5, 6], ddof=1))
    assert res.min_p == pytest.approx(1.0 / 32.0)
    assert res.p == pytest.approx(1.0 / 32.0)

    # n = 4 with one negative: deltas = [3, 2, 1, -1], sum = 5;
    # 3 of 8 pairs reach |sum| >= 5: (+3,+2,+1,+1)=7, (+3,+2,+1,-1)=5, (+3,+2,-1,+1)=5 => p = 3/8
    res4 = sign_flip([3.0, 2.0, 1.0, -1.0])
    assert res4.exact is True
    assert res4.min_p == pytest.approx(1.0 / 8.0)
    assert res4.p == pytest.approx(3.0 / 8.0)

    # Exact zero mean -> p = 1.0
    res0 = sign_flip([2.0, -2.0, 1.0, -1.0])
    assert res0.p == pytest.approx(1.0)
    assert res0.min_p == pytest.approx(1.0 / 8.0)

    # All zeros -> p = 1.0
    res_zero = sign_flip([0.0, 0.0, 0.0, 0.0])
    assert res_zero.mean == 0.0
    assert res_zero.sd == 0.0
    assert res_zero.p == 1.0

    # Single sample -> sd = 0.0, p = 1.0, min_p = 1.0
    res1 = sign_flip([5.0])
    assert res1.sd == 0.0
    assert res1.p == 1.0
    assert res1.min_p == 1.0


def test_sign_flip_monte_carlo():
    deltas = np.ones(20, dtype=float)
    r1 = sign_flip(deltas, n_perm=1000, seed=42)
    r2 = sign_flip(deltas, n_perm=1000, seed=42)
    assert r1.exact is False
    assert r1 == r2
    assert r1.min_p == pytest.approx(1.0 / 1001.0)
    assert r1.p == pytest.approx(1.0 / 1001.0)


def test_holm_known_values_and_order():
    # Input in non-sorted order: sorted = [0.005, 0.01, 0.04, 0.20]
    # Multipliers [4, 3, 2, 1] -> [0.02, 0.03, 0.08, 0.20]
    pvals = [0.04, 0.005, 0.20, 0.01]
    adj = holm(pvals)
    np.testing.assert_allclose(adj, [0.08, 0.02, 0.20, 0.03])

    # Monotonicity enforcement: [0.01, 0.012, 0.5] -> raw [0.03, 0.024, 0.5] -> [0.03, 0.03, 0.5]
    np.testing.assert_allclose(holm([0.01, 0.012, 0.5]), [0.03, 0.03, 0.5])
    assert holm([]).size == 0


def test_bh_known_values_and_order():
    # Sorted = [0.005, 0.01, 0.04, 0.20], m = 4
    # Scaled = [0.02, 0.02, 0.053333..., 0.20]
    pvals = [0.04, 0.005, 0.20, 0.01]
    adj = bh(pvals)
    np.testing.assert_allclose(adj, [0.04 * 4 / 3, 0.02, 0.20, 0.02])

    # Backward monotonicity: [0.01, 0.04, 0.03] -> sorted [0.01, 0.03, 0.04]
    # scaled [0.03, 0.045, 0.04] -> step-up [0.03, 0.04, 0.04] -> input order [0.03, 0.04, 0.04]
    np.testing.assert_allclose(bh([0.01, 0.04, 0.03]), [0.03, 0.04, 0.04])
    assert bh([]).size == 0


def test_wilson_known_values():
    # k=50, n=100, z=1.96 -> symmetric around 0.5
    lo, hi = wilson(50, 100, z=1.96)
    assert lo == pytest.approx(0.40382983, abs=1e-6)
    assert hi == pytest.approx(0.59617017, abs=1e-6)

    # Boundary k=0 and k=n
    lo0, hi0 = wilson(0, 32, z=1.96)
    assert lo0 == 0.0
    assert hi0 == pytest.approx((1.96**2 / 32) / (1 + 1.96**2 / 32), abs=1e-12)
    lo1, hi1 = wilson(32, 32, z=1.96)
    assert hi1 == 1.0
    assert lo1 == pytest.approx(1.0 - hi0, abs=1e-12)

    # Vectorised input
    los, his = wilson(np.array([0, 16, 32]), 32)
    assert los.shape == (3,)
    assert np.all((0.0 <= los) & (los <= his) & (his <= 1.0))


def test_paired_runs_empty_stimulus_matches_blank():
    brain = _FakeBrain(n=12, batch=4, dt=0.02)
    stim_rates, blank_rates = paired_runs(
        brain, stim=None, blank=None, seeds=[0, 1, 2], steps=25, warm=5
    )
    assert stim_rates.shape == (12, 12)
    np.testing.assert_array_equal(stim_rates, blank_rates)

    # Empty injection list also matches blank identically
    stim_empty, blank_empty = paired_runs(
        brain, stim=[], blank=(), seeds=[0, 1], steps=20, readout=[0, 3, 7]
    )
    assert stim_empty.shape == (3, 8)
    np.testing.assert_array_equal(stim_empty, blank_empty)


def test_paired_runs_stimulus_increases_target_rate():
    brain = _FakeBrain(n=10, batch=2, dt=0.02)
    stim_rates, blank_rates = paired_runs(
        brain,
        stim=[(np.array([2, 5]), 1.0)],
        blank=None,
        seeds=[0, 1, 2],
        steps=20,
        warm=2,
    )
    assert stim_rates.shape == (10, 6)
    # Stimulated neurons fire every step (50 Hz); unstimulated match blank exactly
    np.testing.assert_allclose(stim_rates[2], 50.0)
    np.testing.assert_allclose(stim_rates[5], 50.0)
    np.testing.assert_array_equal(stim_rates[0], blank_rates[0])
