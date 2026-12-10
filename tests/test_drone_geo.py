import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))

from autonomy.geo import HomeFrame


def test_to_local_across_antimeridian():
    frame = HomeFrame(0.0, 179.9)
    x, y, _ = frame.to_local(0.0, -179.9)
    assert x == pytest.approx(22264.0, abs=1.0)
    assert y == pytest.approx(0.0, abs=1.0)


def test_to_latlon_wraps_longitude():
    frame = HomeFrame(0.0, 179.9)
    x, y, _ = frame.to_local(0.0, -179.9)
    _, lon, _ = frame.to_latlon(x, y)
    assert lon == pytest.approx(-179.9, abs=1e-6)
    assert -180.0 <= lon < 180.0


def test_ordinary_longitude_unchanged():
    frame = HomeFrame(10.0, 20.0)
    x, y, _ = frame.to_local(10.001, 20.001)
    lat, lon, _ = frame.to_latlon(x, y)
    assert lat == pytest.approx(10.001, abs=1e-9)
    assert lon == pytest.approx(20.001, abs=1e-9)
