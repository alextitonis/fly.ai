"""pytest tests/test_localize.py -q -- drone/autonomy/localize.py: a non-finite fix must be
rejected, not fused (issue #169).

FusedLocalizer.correct_xy gates a fix with `>` comparisons, and every comparison with
NaN is False, so a fix whose xy or covariance R contains NaN (or inf) was never gated
out: the Kalman gain and residual became NaN, p and P became NaN, and every later
predict/correct/pose stayed NaN for the rest of the flight. One bad beacon sighting
is enough: beacon.fix_from returns a fix for a NaN depression/bearing, and
mission.py passes it straight to correct_xy.

No SITL or hardware: correct_xy is driven directly on a fresh FusedLocalizer.
"""
import numpy as np
import pytest

from drone.autonomy.core import Motion
from drone.autonomy.localize import FusedLocalizer


def test_correct_xy_rejects_nan_fix():
    loc = FusedLocalizer(0.0, 0.0)
    assert loc.correct_xy(np.array([np.nan, 0.0]), np.eye(2)) is False
    assert loc.rejected == 1
    pose = loc.pose()
    assert (pose.x, pose.y) == (0.0, 0.0)
    assert np.isfinite(pose.sigma)


def test_correct_xy_rejects_nonfinite_covariance():
    loc = FusedLocalizer(0.0, 0.0)
    assert loc.correct_xy(np.array([1.0, 0.0]), np.array([[np.inf, 0.0], [0.0, 1.0]])) is False
    assert loc.correct_xy(np.array([1.0, 0.0]), np.array([[np.nan, 0.0], [0.0, 1.0]])) is False
    assert loc.rejected == 2
    pose = loc.pose()
    assert (pose.x, pose.y) == (0.0, 0.0)
    assert np.isfinite(pose.sigma)


def test_correct_xy_rejects_inf_fix():
    loc = FusedLocalizer(0.0, 0.0)
    assert loc.correct_xy(np.array([np.inf, 0.0]), np.eye(2)) is False
    assert loc.rejected == 1
    assert np.all(np.isfinite([loc.pose().x, loc.pose().y, loc.pose().sigma]))


def test_correct_xy_still_accepts_finite_fix_after_rejection():
    loc = FusedLocalizer(0.0, 0.0)
    assert loc.correct_xy(np.array([np.nan, 0.0]), np.eye(2)) is False
    assert loc.correct_xy(np.array([0.5, 0.0]), np.eye(2)) is True
    assert loc.pose().x > 0.0
    assert np.isfinite(loc.pose().sigma)


def test_correct_xy_rejected_fix_leaves_error_bound_untouched():
    # Review on #170 (nalaa-tralalaa): the along-path error is correlated, so a
    # rejected fix must not fold it into P and zero `run` — with 1.2 m run before
    # the bad fix and 1.2 m after, folding early would read sigma ~1.70 m
    # instead of 2.40 m. Drive 10 m at 10 m/s for 1 s to build run = 1.2 m.
    loc = FusedLocalizer(0.0, 0.0)
    loc.predict(Motion(v_forward=10.0, v_left=0.0, yaw_rate=0.0, heading=None, z=0.0, t=1.0), dt=1.0)
    assert loc.run == pytest.approx(1.2)
    P_before = loc.P.copy()
    assert loc.correct_xy(np.array([np.nan, 0.0]), np.eye(2)) is False
    assert loc.rejected == 1
    assert loc.run == pytest.approx(1.2)
    assert np.array_equal(loc.P, P_before)
