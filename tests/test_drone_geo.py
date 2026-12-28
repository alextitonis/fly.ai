"""Tests for HomeFrame longitude wrapping at the antimeridian."""
from __future__ import annotations

import sys
from pathlib import Path

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.geo import HomeFrame  # noqa: E402


def test_to_local_takes_the_short_way_across_the_antimeridian() -> None:
    home = HomeFrame(0.0, 179.9)
    x, y, _ = home.to_local(0.0, -179.9)   # 0.2 degrees east, across the dateline
    assert 22_000 < x < 22_500
    assert y == 0.0
    x_west, _, _ = HomeFrame(0.0, -179.9).to_local(0.0, 179.9)
    assert -22_500 < x_west < -22_000


def test_to_latlon_wraps_back_into_range() -> None:
    lat, lon, _ = HomeFrame(0.0, 179.9).to_latlon(30_000.0, 0.0)
    assert lat == 0.0
    assert -180.0 <= lon < 180.0
    assert abs(lon - (-179.8305)) < 1e-3


def test_round_trip_away_from_the_antimeridian_is_unchanged() -> None:
    home = HomeFrame(-6.2, 106.8, alt=10.0)
    x, y, z = home.to_local(-6.19, 106.81, alt=25.0)
    lat, lon, alt = home.to_latlon(x, y, z)
    assert abs(lat - (-6.19)) < 1e-9
    assert abs(lon - 106.81) < 1e-9
    assert alt == 25.0
