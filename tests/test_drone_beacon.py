"""fix_from: geometry that is not geometry returns None, not a fix on the wrong side of home."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.beacon import Sighting, fix_from  # noqa: E402

HOME = np.zeros(2)


def _fix(depression_deg: float, bearing: float = 0.0):
    return fix_from(Sighting(bearing, np.radians(depression_deg), 0.0),
                    0.0, 11.0, HOME, 1.0, 0.01, 0.01, 0.01)


def test_a_normal_sighting_still_fixes():
    xy, cov = _fix(45.0)
    assert np.allclose(xy, [-10.0, 0.0])        # 10 m of height, 45 degrees down: 10 m out
    assert np.all(np.isfinite(cov))


@pytest.mark.parametrize("deg", [91.0, 120.0, 180.0])
def test_depression_past_straight_down_is_no_fix(deg):
    # tan() is negative past 90 degrees, so the range flipped sign and the drone
    # was placed on the opposite side of home.
    assert _fix(deg) is None


def test_nan_sighting_is_no_fix():
    assert _fix(float("nan")) is None
    assert _fix(45.0, bearing=float("nan")) is None
