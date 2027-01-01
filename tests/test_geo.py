"""HomeFrame: GPS lat/lon <-> the home frame (metres east/north/up of the dock).

MavGps builds every real-GPS pose through this and nothing pinned it: dropping the
cos(latitude) longitude scale (a degree of longitude is half as wide at 60N as at
the equator) or swapping east/north would pass every sim test, because the sim
works in metres already, and only show up as a drone patrolling the wrong field.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.geo import HomeFrame, R_EARTH  # noqa: E402


def test_homeframe_axes_and_latitude_scale():
    hf = HomeFrame(60.0, 10.0, 100.0)
    x, y, z = hf.to_local(60.0, 11.0, 130.0)       # one degree east, 30 m up
    assert abs(x - np.radians(1.0) * R_EARTH * 0.5) < 1e-6   # cos(60) = 0.5
    assert y == 0.0 and z == 30.0
    x, y, z = hf.to_local(61.0, 10.0)              # one degree north, no altitude given
    assert x == 0.0 and abs(y - np.radians(1.0) * R_EARTH) < 1e-6 and z == 0.0
    assert hf.to_local(60.0, 10.0, 100.0) == (0.0, 0.0, 0.0)   # home itself


def test_homeframe_roundtrip_off_the_equator():
    for lat, lon in [(0.0, 0.0), (60.0, 10.0), (-33.9, 151.2), (37.4, -122.1)]:
        hf = HomeFrame(lat, lon, 25.0)
        la, lo, al = hf.to_latlon(*hf.to_local(lat + 0.001, lon + 0.002, 40.0))
        assert abs(la - (lat + 0.001)) < 1e-9 and abs(lo - (lon + 0.002)) < 1e-9 and al == 40.0
        x, y, z = hf.to_local(*hf.to_latlon(123.0, -456.0, 7.0))
        assert abs(x - 123.0) < 1e-6 and abs(y + 456.0) < 1e-6 and z == 7.0


def test_homeframe_across_the_antimeridian():
    hf = HomeFrame(0.0, 179.999)                     # dock just west of the antimeridian
    x, y, z = hf.to_local(0.0, -179.999)             # a fix 0.002 degrees east, across +/-180
    assert abs(x - np.radians(0.002) * R_EARTH) < 1e-6 and y == 0.0 and z == 0.0
    la, lo, al = hf.to_latlon(500.0, 0.0)            # 500 m east crosses it: longitude wraps, not 180.0035
    assert la == 0.0 and -180.0 <= lo < 180.0 and abs(lo - (179.999 + np.degrees(500.0 / R_EARTH) - 360.0)) < 1e-9
    x2, _, _ = hf.to_local(la, lo)                   # and the wrapped longitude reads back as 500 m east
    assert abs(x2 - 500.0) < 1e-6
