"""The home frame across the antimeridian: a dock at lon 179.9999 and a fix at
-179.9999 are 22 m apart, not 40,000 km, and a point east of the dock spells
its longitude negative again instead of past 180."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.geo import HomeFrame  # noqa: E402


def test_to_local_crosses_the_antimeridian_the_short_way():
    east = HomeFrame(0.0, 179.9999)
    x, y, _ = east.to_local(0.0, -179.9999)
    assert 20.0 < x < 25.0 and y == 0.0
    west = HomeFrame(0.0, -179.9999)
    x, y, _ = west.to_local(0.0, 179.9999)
    assert -25.0 < x < -20.0 and y == 0.0


def test_to_latlon_wraps_back_into_range():
    frame = HomeFrame(0.0, 179.9999)
    lat, lon, _ = frame.to_latlon(100.0, 0.0)
    assert lat == 0.0 and -180.0 <= lon < -179.999
    # and the wrapped spelling reads back as the same local point
    x, y, _ = frame.to_local(lat, lon)
    assert np.allclose([x, y], [100.0, 0.0], atol=1e-6)


def test_ordinary_longitudes_are_unchanged():
    frame = HomeFrame(51.5, -0.12)
    x, y, _ = frame.to_local(51.501, -0.119)
    assert np.allclose([x, y], [69.298, 111.319], atol=1e-3)
    lat, lon, _ = frame.to_latlon(x, y)
    assert np.allclose([lat, lon], [51.501, -0.119], atol=1e-9)

def test_non_finite_or_impossible_home_and_fix_are_refused():
    for lat, lon in [(0.0, float("inf")), (float("nan"), 0.0), (91.0, 0.0), (-90.1, 0.0)]:
        with pytest.raises(ValueError):
            HomeFrame(lat, lon)
    frame = HomeFrame(0.0, 0.0)
    with pytest.raises(ValueError):
        frame.to_local(0.0, float("inf"))
    with pytest.raises(ValueError):
        frame.to_latlon(float("nan"), 0.0)


def test_boundary_spellings_and_antipode_sign_are_pinned():
    assert HomeFrame(0.0, 180.0).lon0 == -180.0
    assert HomeFrame(0.0, 370.0).lon0 == 10.0
    frame = HomeFrame(0.0, 180.0)
    assert frame.to_local(0.0, 180.0)[:2] == (0.0, 0.0)
    west = HomeFrame(0.0, -179.9999)
    lat, lon, _ = west.to_latlon(-100.0, 0.0)
    assert lat == 0.0 and 179.999 < lon < 180.0
    x, _, _ = HomeFrame(0.0, 0.0).to_local(0.0, 180.0)
    assert x < 0.0
