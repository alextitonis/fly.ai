"""HomeFrame across the antimeridian: longitude is circular, the local frame is not.

A dock at lon 179.999 with the drone 222 m east of it reports lon -179.999;
the raw difference is -359.998 degrees, which placed the drone 40,074 km
west of home instead of 222 m east. to_latlon likewise handed back
lon 180.0035, outside the [-180, 180] every GPS consumer expects.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.geo import HomeFrame, R_EARTH  # noqa: E402


def test_to_local_crosses_the_dateline_the_short_way():
    hf = HomeFrame(0.0, 179.999)
    x, y, _ = hf.to_local(0.0, -179.999)          # 0.002 degrees east, across 180
    assert abs(x - np.radians(0.002) * R_EARTH) < 1e-6 and y == 0.0
    hf = HomeFrame(0.0, -179.999)
    x, _, _ = hf.to_local(0.0, 179.999)           # and 0.002 degrees west
    assert abs(x + np.radians(0.002) * R_EARTH) < 1e-6


def test_to_latlon_stays_inside_minus_180_to_180():
    hf = HomeFrame(0.0, 179.999)
    _, lon, _ = hf.to_latlon(500.0, 0.0)          # 500 m east crosses the dateline
    assert -180.0 <= lon < 180.0
    assert abs(lon - (179.999 + np.degrees(500.0 / R_EARTH) - 360.0)) < 1e-9
    # roundtrip across the dateline still lands back on the same metres
    x, y, _ = hf.to_local(*hf.to_latlon(500.0, -30.0))
    assert abs(x - 500.0) < 1e-6 and abs(y + 30.0) < 1e-6
