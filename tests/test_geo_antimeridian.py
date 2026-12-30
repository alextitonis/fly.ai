"""A GPS fix just across the antimeridian is still metres from the dock."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.geo import HomeFrame, R_EARTH


@pytest.mark.parametrize("direction", [1, -1])
def test_crossing_antimeridian_takes_short_east_west_path(direction):
    home = HomeFrame(60.0, direction * 179.999, 10.0)
    x, y, z = home.to_local(60.0, -direction * 179.999, 13.0)
    assert x == pytest.approx(direction * np.radians(0.002) * R_EARTH * 0.5)
    assert (y, z) == (0.0, 3.0)


@pytest.mark.parametrize("direction", [1, -1])
def test_inverse_crossing_returns_gps_longitude(direction):
    home = HomeFrame(0.0, direction * 179.999, 10.0)
    east = direction * np.radians(0.002) * R_EARTH
    lat, lon, alt = home.to_latlon(east, 0.0, 3.0)
    assert lon == pytest.approx(-direction * 179.999, abs=1e-10)
    assert (lat, alt) == (0.0, 13.0)
    assert home.to_local(lat, lon, alt) == pytest.approx((east, 0.0, 3.0))


def test_both_longitudes_at_antimeridian_refer_to_same_dock():
    assert HomeFrame(0.0, 180.0).to_local(0.0, -180.0) == (0.0, 0.0, 0.0)
