"""Tests for FusedLocalizer scale-drift preservation when outlier fixes are rejected."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.core import GpsFix, Motion  # noqa: E402
from autonomy.localize import FusedLocalizer  # noqa: E402


def test_rejected_fixes_do_not_fold_and_shrink_along_path_scale_drift() -> None:
    """Repeated rejected GPS/beacon outliers must leave P, run, and sigma identical to no-fix dead reckoning."""
    baseline = FusedLocalizer(0.0, 0.0, 0.0)
    attacked = FusedLocalizer(0.0, 0.0, 0.0)

    for step in range(20):
        m = Motion(v_forward=2.0, v_left=0.0, yaw_rate=0.0, heading=0.0, z=6.0, t=float(step + 1))
        baseline.predict(m, dt=1.0)
        attacked.predict(m, dt=1.0)
        # Outlier 500 m away with 3 m accuracy: stays inside the trace(P) < 4*trace(R) gate window across 40 m.
        accepted = attacked.correct_xy(np.array([500.0, 500.0]), np.eye(2) * 3.0 ** 2, gps=True)
        assert not accepted

    assert attacked.rejected == 20
    assert attacked.fixes == 0
    assert np.isclose(attacked.run, baseline.run)
    assert np.allclose(attacked.P, baseline.P)
    assert np.isclose(attacked.pose().sigma, baseline.pose().sigma)
    # After 40 m of dead reckoning with scale_drift=0.12, sigma must stay well above MissionConfig.max_sigma (4.0 m).
    assert attacked.pose().sigma > 4.0


def test_nonfinite_fixes_leave_the_filter_ready_for_the_next_fix() -> None:
    loc = FusedLocalizer()
    loc.predict(Motion(v_forward=2.0, v_left=0.0, yaw_rate=0.0, heading=0.0, z=6.0, t=1.0), dt=1.0)
    pose, covariance, run = loc.pose(), loc.P.copy(), loc.run

    loc.correct(GpsFix(x=np.nan, y=0.0, z=6.0, accuracy=1.0, t=1.0))
    loc.correct(GpsFix(x=2.0, y=0.0, z=6.0, accuracy=np.inf, t=1.0))
    assert not loc.correct_xy(pose.xy, np.array([[1.0, np.nan], [np.nan, 1.0]]))
    assert loc.rejected == 3 and loc.fixes == 0
    assert loc.pose() == pose and loc.run == run
    np.testing.assert_array_equal(loc.P, covariance)

    loc.correct(GpsFix(x=2.5, y=0.0, z=6.0, accuracy=1.0, t=1.0))
    assert loc.fixes == 1 and 2.0 < loc.pose().x < 2.5


def test_accepted_fix_still_folds_scale_drift_identically() -> None:
    """When a fix passes the gate, along-path scale drift is folded into P and reset to 0 as before."""
    loc = FusedLocalizer(0.0, 0.0, 0.0)
    for step in range(5):
        loc.predict(Motion(v_forward=2.0, v_left=0.0, yaw_rate=0.0, heading=0.0, z=6.0, t=float(step + 1)), dt=1.0)
    assert loc.run > 0.0
    sigma_before = loc.pose().sigma

    loc.correct(GpsFix(x=10.5, y=0.0, z=6.0, accuracy=1.0, t=5.0))
    assert loc.fixes == 1
    assert loc.rejected == 0
    assert loc.run == 0.0
    assert loc.pose().sigma < sigma_before
    assert 10.0 < loc.pose().x <= 10.5
