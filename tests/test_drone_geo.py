"""HomeFrame across the antimeridian: a dock near +/-180 longitude, a patrol a few hundred metres across it."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.geo import HomeFrame  # noqa: E402


def test_to_local_crosses_the_antimeridian_the_short_way():
    # 0.002 degrees east of the dock at the equator is ~223 m, not ~40,075 km the long way round.
    x, y, _ = HomeFrame(0.0, 179.999).to_local(0.0, -179.999)
    assert 200.0 < x < 250.0 and y == 0.0
    x, _, _ = HomeFrame(0.0, -179.999).to_local(0.0, 179.999)
    assert -250.0 < x < -200.0


def test_to_latlon_stays_a_valid_longitude_past_the_antimeridian():
    lat, lon, _ = HomeFrame(0.0, 179.999).to_latlon(300.0, 0.0)
    assert lat == 0.0 and -180.0 <= lon < -179.99
    # and it round-trips back to the same local point
    x, y, _ = HomeFrame(0.0, 179.999).to_local(lat, lon)
    assert np.isclose(x, 300.0, atol=1e-6) and y == 0.0
