"""MavLinkIO.height(): only a downward, in-range DISTANCE_SENSOR reading is a height.

PX4 streams every fitted distance sensor as DISTANCE_SENSOR. A forward obstacle
sensor 3 m from a tree must not read as "3 m above the ground" at 12 m up, and a
below-minimum return (0 cm, no valid echo) must not read as "on the ground":
both feed the lander's height, so either one can put the drone down early.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path
from types import SimpleNamespace

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

try:
    import pymavlink  # noqa: F401
except ImportError:  # mav_backend imports pymavlink; stub it like test_mav_battery
    _pm = types.ModuleType("pymavlink")
    _mu = types.ModuleType("pymavlink.mavutil")
    _mu.mavlink = types.SimpleNamespace(MAV_MODE_FLAG_SAFETY_ARMED=128)
    _pm.mavutil = _mu
    sys.modules["pymavlink"] = _pm
    sys.modules["pymavlink.mavutil"] = _mu

from autonomy.mav_backend import MavLinkIO  # noqa: E402


class _Dist:
    def __init__(self, current, orientation=25, min_distance=20, max_distance=4000, time_boot_ms=1000):
        self.current_distance = current
        self.orientation = orientation
        self.min_distance = min_distance
        self.max_distance = max_distance
        self.time_boot_ms = time_boot_ms

    def get_type(self):
        return "DISTANCE_SENSOR"

    def get_srcSystem(self):
        return 1


class _Conn:
    target_system = 1
    target_component = 1

    def __init__(self, msgs):
        self.msgs = list(msgs)

    def recv_match(self, blocking=False, timeout=0.0, type=None):
        return self.msgs.pop(0) if self.msgs else None


def _io(msgs=()):
    io = object.__new__(MavLinkIO)
    io.c = _Conn(msgs)
    io.last = {"LOCAL_POSITION_NED": SimpleNamespace(z=-2.0)}   # estimate: 12 m over home
    io.boot_ms = 1100
    io.seen_ms = {}
    io.statustext = []
    io.wall = 0.0
    io.home_d = 10.0
    return io


def test_downward_in_range_reading_is_the_height():
    io = _io()
    io.last["DISTANCE_SENSOR"] = _Dist(1200)
    assert io.height() == 12.0
    io.last["DISTANCE_SENSOR"] = _Dist(650)
    assert io.height() == 6.5


def test_forward_sensor_reading_is_not_a_height():
    io = _io()
    io.last["DISTANCE_SENSOR"] = _Dist(300, orientation=0)      # obstacle 3 m ahead
    assert io.height() == 12.0                                  # the estimate, not 3.0


def test_below_minimum_reading_is_not_ground():
    io = _io()
    io.last["DISTANCE_SENSOR"] = _Dist(0)                       # no valid echo
    assert io.height() == 12.0
    io.last["DISTANCE_SENSOR"] = _Dist(5)                       # under the 20 cm minimum
    assert io.height() == 12.0


def test_forward_reading_does_not_overwrite_the_downward_one():
    io = _io([_Dist(1200), _Dist(300, orientation=0), _Dist(1250)])
    io.pump()
    assert io.last["DISTANCE_SENSOR"].current_distance == 1250
    assert io.height() == 12.5
