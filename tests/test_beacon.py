"""pytest tests/test_beacon.py -q -- drone/autonomy/beacon.py: fix_from must reject
sightings whose depression is past straight down (issue #185).

Past pi/2 the tangent is negative, so `rng = dz / tan(depression)` is negative and
`xy = home - rng * u` lands on the opposite side of home from the light — a mirrored
fix with plausible covariance, which mission.py feeds to correct_xy (whose sigma gate
is wide open exactly when the estimate is lost). A NaN depression, bearing or height
slips past the old `dz < 1.0 or depression < radians(2)` check the same way and
returns a NaN fix.

No SITL or hardware: fix_from is driven directly with dz = 11 m (z = 12, mast = 1).
"""
import math

import numpy as np
import pytest

from drone.autonomy.beacon import Sighting, fix_from

HOME = np.zeros(2)
SD = math.radians(1.0)


def fix(depression_deg, bearing_deg=0.0, heading=0.0, z=12.0, mast=1.0):
    s = Sighting(bearing=math.radians(bearing_deg), depression=math.radians(depression_deg), t=0.0)
    return fix_from(s, heading, z, HOME, mast, SD, SD, SD)


def test_valid_depression_unchanged():
    got = fix(30.0)
    assert got is not None
    xy, _ = got
    # rng = 11 / tan(30deg) = 19.05, heading+bearing = 0 -> xy = home - rng * [1, 0]
    assert xy == pytest.approx([-19.05, 0.0], abs=0.01)


def test_depression_past_90_returns_none():
    assert fix(100.0) is None
    assert fix(135.0) is None


def test_depression_straight_down_returns_home():
    # Exactly pi/2: the light is straight below, range ~0, so the fix is home itself.
    got = fix(90.0)
    assert got is not None
    xy, _ = got
    assert xy == pytest.approx([0.0, 0.0], abs=0.01)


def test_nan_depression_returns_none():
    s = Sighting(bearing=0.0, depression=float("nan"), t=0.0)
    assert fix_from(s, 0.0, 12.0, HOME, 1.0, SD, SD, SD) is None


def test_inf_depression_returns_none():
    s = Sighting(bearing=0.0, depression=float("inf"), t=0.0)
    assert fix_from(s, 0.0, 12.0, HOME, 1.0, SD, SD, SD) is None


def test_nan_bearing_returns_none():
    s = Sighting(bearing=float("nan"), depression=math.radians(30.0), t=0.0)
    assert fix_from(s, 0.0, 12.0, HOME, 1.0, SD, SD, SD) is None


def test_nan_height_returns_none():
    s = Sighting(bearing=0.0, depression=math.radians(30.0), t=0.0)
    assert fix_from(s, 0.0, float("nan"), HOME, 1.0, SD, SD, SD) is None


def test_nan_heading_returns_none():
    s = Sighting(bearing=0.0, depression=math.radians(30.0), t=0.0)
    assert fix_from(s, float("nan"), 12.0, HOME, 1.0, SD, SD, SD) is None


def test_low_depression_still_rejected():
    assert fix(1.0) is None
