"""Tests for HomeFrame across the antimeridian (longitude +/-180)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.geo import HomeFrame  # noqa: E402


def test_to_local_takes_the_short_way_across_the_antimeridian() -> None:
    home = HomeFrame(0.0, 179.9)
    x, y, _ = home.to_local(0.0, -179.9)
    # 0.2 degrees east of home, not 359.8 degrees west
    assert np.isclose(x, np.radians(0.2) * 6_378_137.0)
    assert y == 0.0


def test_to_latlon_wraps_back_into_range() -> None:
    home = HomeFrame(0.0, 179.9)
    _, lon, _ = home.to_latlon(np.radians(0.2) * 6_378_137.0, 0.0)
    assert np.isclose(lon, -179.9)


def test_away_from_the_antimeridian_is_unchanged() -> None:
    home = HomeFrame(51.5, -0.12, alt=30.0)
    x, y, z = home.to_local(51.51, -0.11, alt=45.0)
    lat, lon, alt = home.to_latlon(x, y, z)
    assert np.isclose(lat, 51.51)
    assert np.isclose(lon, -0.11)
    assert alt == 45.0
