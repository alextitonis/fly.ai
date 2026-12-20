"""fix_from: a depression past straight-down is useless geometry, not a fix
on the wrong side of home."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.beacon import Sighting, fix_from  # noqa: E402

HOME = np.zeros(2)


def _fix(depression_deg: float):
    return fix_from(Sighting(0.0, math.radians(depression_deg), 0.0),
                    0.0, 11.0, HOME, 1.0, 0.01, 0.01, 0.01)


def test_normal_sighting_fixes_position():
    xy, _ = _fix(45.0)  # dz = 10, range = 10 along +x heading
    assert np.allclose(xy, [-10.0, 0.0])


def test_depression_past_straight_down_is_no_fix():
    # tan(100 deg) < 0, so the range would flip the fix to +1.94 m: the
    # wrong side of home.
    assert _fix(100.0) is None
    assert _fix(90.0) is None


def test_non_finite_sighting_is_no_fix():
    assert _fix(math.nan) is None
