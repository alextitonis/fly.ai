"""HomeFrame's metres are WGS-84 metres at home's latitude, not equatorial ones.

geo.py scaled both axes by the equatorial radius R_EARTH. A degree of
latitude is the meridional radius M(phi) -- 110574 m at the equator against
the equatorial 111319 m -- so every GPS fix's northing was stretched by up
to 0.67% (6.7 m per km at the equator, 1.3 m/km at PX4 SITL's Zurich home),
and eastings were up to 0.33% short. MavGps feeds these metres to a
localizer that fuses them with motion and PX4 metres, so the stretch is a
systematic pull on the estimate, and the "under 1 cm of error per km" the
docstring promises was off by two to three orders of magnitude.

Truth here is the WGS-84 meridian arc by its standard series and the
parallel arc N(phi) cos(phi) d_lambda, computed independently of geo.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from drone_fakes import DRONE_DIR  # noqa: E402,F401  (puts drone/ on sys.path)

from autonomy.geo import HomeFrame  # noqa: E402

A = 6_378_137.0
F = 1 / 298.257223563
E2 = F * (2 - F)


def _meridian_arc(phi: float) -> float:
    e4, e6 = E2 ** 2, E2 ** 3
    return A * ((1 - E2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
                - (3 * E2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * np.sin(2 * phi)
                + (15 * e4 / 256 + 45 * e6 / 1024) * np.sin(4 * phi)
                - (35 * e6 / 3072) * np.sin(6 * phi))


def _parallel_arc(lat_deg: float, dlon_deg: float) -> float:
    s = np.sin(np.radians(lat_deg))
    return float(A / np.sqrt(1 - E2 * s * s) * np.cos(np.radians(lat_deg)) * np.radians(dlon_deg))


@pytest.mark.parametrize("lat0", [0.0, 47.397742, 70.0])
@pytest.mark.parametrize("ddeg", [0.0009, 0.009, 0.027])   # ~100 m, ~1 km, ~3 km
def test_homeframe_metres_match_wgs84(lat0, ddeg):
    frame = HomeFrame(lat0, 8.0, 400.0)
    x, y, _ = frame.to_local(lat0 + ddeg, 8.0 + ddeg, 400.0)
    north = _meridian_arc(np.radians(lat0 + ddeg)) - _meridian_arc(np.radians(lat0))
    east = _parallel_arc(lat0, ddeg)
    budget = 0.01 * max(1.0, ddeg / 0.009)   # the docstring's 1 cm per km
    assert abs(y - north) < budget
    assert abs(x - east) < budget


def test_homeframe_round_trip_and_origin():
    frame = HomeFrame(47.397742, 8.545594, 488.0)
    assert frame.to_local(47.397742, 8.545594, 488.0) == (0.0, 0.0, 0.0)
    lat, lon, alt = frame.to_latlon(*frame.to_local(47.41, 8.56, 500.0))
    assert lat == pytest.approx(47.41, abs=1e-9)
    assert lon == pytest.approx(8.56, abs=1e-9)
    assert alt == 500.0
