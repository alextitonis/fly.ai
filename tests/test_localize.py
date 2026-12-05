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
