"""Tests for HomeFrame across the antimeridian (longitude +/-180)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.geo import HomeFrame  # noqa: E402


def test_gps_fix_across_antimeridian_is_metres_east_not_a_world_away() -> None:
    # Home just west of the antimeridian; a fix just east of it is ~22 m east
    # (0.0002 degrees at the equator), not ~40,000 km west.
    frame = HomeFrame(0.0, 179.9999)
    x, y, z = frame.to_local(0.0, -179.9999)
    assert math.isclose(x, 22.26, abs_tol=0.01)
    assert y == 0.0
    assert z == 0.0


def test_gps_fix_across_antimeridian_the_other_way_is_metres_west() -> None:
    frame = HomeFrame(0.0, -179.9999)
    x, _, _ = frame.to_local(0.0, 179.9999)
    assert math.isclose(x, -22.26, abs_tol=0.01)


def test_to_latlon_wraps_back_across_antimeridian() -> None:
    frame = HomeFrame(0.0, 179.9999)
    lat, lon, _ = frame.to_latlon(22.2639, 0.0)
    assert lat == 0.0
    assert math.isclose(lon, -179.9999, abs_tol=1e-6)


def test_ordinary_longitudes_are_unchanged() -> None:
    frame = HomeFrame(51.5, -0.12, 10.0)
    x, y, z = frame.to_local(51.5009, -0.119, 12.0)
    lat, lon, alt = frame.to_latlon(x, y, z)
    assert math.isclose(lat, 51.5009, abs_tol=1e-9)
    assert math.isclose(lon, -0.119, abs_tol=1e-9)
    assert alt == 12.0
