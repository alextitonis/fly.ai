"""MavGps must not make the first GPS fix home when it arrives after takeoff (#189).

The module docstring promises home is "the first good fix on the ground". When
wait_ready() collected no fix, gps_home is None, and the first fix MavGps ever sees
can arrive mid-flight — adopting it as home shifts the whole home frame by however
far the drone had flown, so RETURN/LAND aim at a displaced point.
"""
import sys
from types import SimpleNamespace

import numpy as np
import pytest

try:
    import pymavlink  # noqa: F401  (mav_backend imports it; real hardware/SITL has it)
except ImportError:  # pragma: no cover - the stub only lets the module import; MavGps never touches mavutil
    import types
    _stub = types.ModuleType("pymavlink")
    _stub.mavutil = types.SimpleNamespace(mavlink=types.SimpleNamespace())
    sys.modules.setdefault("pymavlink", _stub)

from drone.autonomy.mav_backend import MavGps


class FakeGpsMsg:
    """GPS_RAW_INT shape as MavGps.read() uses it."""
    def __init__(self, lat, lon, alt_m, fix_type=3, time_usec=1):
        self.lat, self.lon, self.alt = int(lat * 1e7), int(lon * 1e7), int(alt_m * 1000)
        self.fix_type, self.time_usec = fix_type, time_usec
        self.eph, self.h_acc = 100, 0


def _latlon(dx_east_m, dy_north_m, alt_m):
    lat = np.degrees(dy_north_m / 6378137.0)
    lon = np.degrees(dx_east_m / 6378137.0)  # cos(0 deg lat) = 1
    return lat, lon, alt_m


def _gps(parked, gps_home=None):
    io = SimpleNamespace(last={}, boot_ms=0)
    if gps_home is not None:
        io.gps_home = gps_home
    v = SimpleNamespace(io=io, parked=parked, t=5.0)
    return MavGps(v), io


def _fix(io, dx, dy, alt, time_usec):
    lat, lon, a = _latlon(dx, dy, alt)
    io.last["GPS_RAW_INT"] = FakeGpsMsg(lat, lon, a, time_usec=time_usec)
    return io


def test_first_fix_airborne_without_gps_home_is_dropped():
    """First fix 30 m E / 40 m N of the dock, drone airborne, no gps_home: no fix at all."""
    gps, io = _gps(parked=False)
    _fix(io, 30.0, 40.0, 16.5, time_usec=100)
    assert gps.read() is None
    assert gps.frame is None


def test_first_fix_airborne_does_not_shift_home():
    """Once parked on the ground the next fix becomes home; the dock then reads as home."""
    gps, io = _gps(parked=False)
    _fix(io, 30.0, 40.0, 16.5, time_usec=100)
    assert gps.read() is None
    # the drone lands on the dock; the next fix there is the first good fix on the ground
    gps.v.parked = True
    _fix(io, 0.0, 0.0, 10.0, time_usec=200)
    fix = gps.read()
    assert fix is not None
    assert (fix.x, fix.y, fix.z) == pytest.approx((0.0, 0.0, 0.0))
    _fix(io, 30.0, 40.0, 16.5, time_usec=300)
    fix = gps.read()
    assert (fix.x, fix.y) == pytest.approx((30.0, 40.0), abs=0.05)  # lat/lon are int-quantised at 1e-7 deg (~1 cm)


def test_first_fix_parked_without_gps_home_is_home():
    """Parked on the dock, no gps_home: the first fix is home, as before."""
    gps, io = _gps(parked=True)
    _fix(io, 0.0, 0.0, 10.0, time_usec=100)
    fix = gps.read()
    assert fix is not None
    assert (fix.x, fix.y, fix.z) == pytest.approx((0.0, 0.0, 0.0))


def test_gps_home_still_wins_when_airborne():
    """wait_ready() did collect a home: an airborne first fix is located against it."""
    from drone.autonomy.geo import HomeFrame
    gps, io = _gps(parked=False, gps_home=HomeFrame(0.0, 0.0, 10.0))
    _fix(io, 30.0, 40.0, 16.5, time_usec=100)
    fix = gps.read()
    assert fix is not None
    assert (fix.x, fix.y, fix.z) == pytest.approx((30.0, 40.0, 6.5), abs=0.05)  # lat/lon int-quantised at 1e-7 deg
