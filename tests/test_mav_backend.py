"""pytest tests/test_mav_backend.py -q -- drone/autonomy/mav_backend.py: MavGps must
not make the first GPS fix home wherever the drone happens to be (issue #189).

MavGps is documented as "GPS_RAW_INT through geo.HomeFrame (home = the first
good fix on the ground)", but nothing checked that the drone is on the ground
when the frame is set: if wait_ready collected no fix_type >= 3 fix in its
3-second settling window, gps_home is None, and the first fix MavGps ever sees
can arrive during TAKEOFF/PATROL, away from the dock. That fix becomes the
origin -- reported to the localizer as (0, 0, 0), wherever the drone actually
is -- and every later fix is offset by the same error, so RETURN/LAND aim at a
point displaced by however far the drone had flown.

No SITL or hardware: MavGps is exercised with a fake vehicle whose io holds
GPS_RAW_INT messages and whose parked flag stands in for "on the ground".
"""
import math

from drone.autonomy.geo import R_EARTH, HomeFrame
from drone.autonomy.mav_backend import MavGps

DOCK = (52.0, 4.0, 10.0)  # lat, lon, alt of the dock


class _Fix:  # stands in for a GPS_RAW_INT message
    def __init__(self, lat, lon, alt, usec, fix_type=3):
        self.lat = int(round(lat * 1e7))
        self.lon = int(round(lon * 1e7))
        self.alt = int(round(alt * 1000))
        self.time_usec = usec
        self.fix_type = fix_type
        self.h_acc = 0
        self.eph = 100


class _IO:
    def __init__(self, gps_home=None):
        self.last = {}
        self.gps_home = gps_home


class _Vehicle:
    def __init__(self, io, parked=True):
        self.io = io
        self.parked = parked
        self.t = 0.0


def _fix_at(dx, dy, dz, usec):
    """A fix dx m east / dy m north / dz m above the dock."""
    lat0, lon0, alt0 = DOCK
    lat = lat0 + math.degrees(dy / R_EARTH)
    lon = lon0 + math.degrees(dx / (R_EARTH * math.cos(math.radians(lat0))))
    return _Fix(lat, lon, alt0 + dz, usec)


def _read(gps, fix):
    gps.v.io.last["GPS_RAW_INT"] = fix
    return gps.read()


def test_first_fix_while_airborne_is_ignored():
    # On unpatched code this returns (0, 0, 0): the airborne fix becomes home.
    gps = MavGps(_Vehicle(_IO(gps_home=None), parked=False))
    assert _read(gps, _fix_at(30, 40, 6.5, usec=1)) is None
    assert gps.frame is None
    assert _read(gps, _fix_at(31, 41, 6.5, usec=2)) is None


def test_first_fix_while_parked_becomes_home():
    gps = MavGps(_Vehicle(_IO(gps_home=None), parked=True))
    fix = _read(gps, _fix_at(0, 0, 0, usec=1))
    assert fix is not None and abs(fix.x) < 0.05 and abs(fix.y) < 0.05 and abs(fix.z) < 0.05
    fix = _read(gps, _fix_at(30, 40, 6.5, usec=2))
    assert fix is not None and abs(fix.x - 30) < 0.05 and abs(fix.y - 40) < 0.05 and abs(fix.z - 6.5) < 0.05


def test_wait_ready_home_is_used_while_airborne():
    gps = MavGps(_Vehicle(_IO(gps_home=HomeFrame(*DOCK)), parked=False))
    fix = _read(gps, _fix_at(30, 40, 6.5, usec=1))
    assert fix is not None and abs(fix.x - 30) < 0.05 and abs(fix.y - 40) < 0.05 and abs(fix.z - 6.5) < 0.05


def test_home_adopted_after_landing_at_dock():
    v = _Vehicle(_IO(gps_home=None), parked=False)
    gps = MavGps(v)
    assert _read(gps, _fix_at(30, 40, 6.5, usec=1)) is None
    v.parked = True  # landed on the dock, motors off
    fix = _read(gps, _fix_at(0, 0, 0, usec=2))
    assert fix is not None and abs(fix.x) < 0.05 and abs(fix.y) < 0.05 and abs(fix.z) < 0.05
