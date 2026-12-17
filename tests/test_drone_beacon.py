"""fix_from rejects geometry with no ground range instead of mirroring the fix."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

from autonomy.beacon import Sighting, fix_from  # noqa: E402

HOME = np.array([0.0, 0.0])


def fix(depression: float, bearing: float = 0.0):
    return fix_from(Sighting(bearing=bearing, depression=depression, t=0.0),
                    x_heading=0.0, z=10.0, home=HOME, mast=1.0,
                    bearing_sd=0.01, depression_sd=0.01, heading_sd=0.01)


def test_normal_sighting_still_fixes() -> None:
    out = fix(math.radians(45))
    assert out is not None
    xy, cov = out
    assert np.allclose(xy, [-9.0, 0.0], atol=1e-9)
    assert np.all(np.isfinite(cov))


def test_depression_past_vertical_is_no_fix() -> None:
    assert fix(math.radians(90)) is None
    assert fix(math.radians(100)) is None


def test_non_finite_sighting_is_no_fix() -> None:
    assert fix(math.nan) is None
    assert fix(math.radians(45), bearing=math.nan) is None
