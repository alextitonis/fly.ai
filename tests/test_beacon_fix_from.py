"""pytest tests/test_beacon_fix_from.py -q -- drone/autonomy/beacon.py: fix_from must
reject sightings whose geometry is useless (issue #185).

Past pi/2 the tangent is negative, so the range comes out negative and the fix
is mirrored to the opposite side of home with plausible covariance; a NaN
depression (or bearing, or height) likewise slips past the old checks and
returns a NaN fix. When the position estimate is already lost,
FusedLocalizer.correct_xy bypasses its gate, so the mirrored fix can be
accepted and the drone flies to the wrong side of home.

No SITL or hardware: fix_from is a pure function of one sighting.
"""
import math

import numpy as np
import pytest

from drone.autonomy.beacon import Sighting, fix_from

HOME = np.zeros(2)


def _sighting(depression_deg, bearing_deg=0.0):
    depression = (math.radians(depression_deg) if math.isfinite(depression_deg)
                  else float("nan"))
    return Sighting(bearing=math.radians(bearing_deg), depression=depression, t=0.0)


def _fix(depression_deg, bearing_deg=0.0, z=12.0):
    return fix_from(_sighting(depression_deg, bearing_deg), 0.0, z, HOME, 1.0,
                    math.radians(1.5), math.radians(1.0), math.radians(1.0))


def test_depression_30_degrees_unchanged():
    got = _fix(30)
    assert got is not None
    xy, _ = got
    # dz = 11 m, rng = 11 / tan(30) = 19.05 m, bearing 0 -> fix 19.05 m behind home.
    assert xy == pytest.approx(np.array([-19.05, 0.0]), abs=0.01)


def test_depression_100_degrees_rejected():
    # On unpatched code this returns a mirrored fix (rng -1.94).
    assert _fix(100) is None


def test_depression_135_degrees_rejected():
    # On unpatched code this returns a mirrored fix (rng -11).
    assert _fix(135) is None


def test_nan_depression_rejected():
    # On unpatched code this returns a NaN fix.
    assert _fix(float("nan")) is None


def test_nan_bearing_rejected():
    assert _fix(30, bearing_deg=float("nan")) is None


def test_nan_height_rejected():
    assert _fix(30, z=float("nan")) is None
