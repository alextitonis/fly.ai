"""Unknown-battery fail-safe (issue #163): MavBattery.level() must never read an unknown
charge as full, and the mission must not launch on it nor keep patrolling on it.

No SITL or hardware: SYS_STATUS messages are plain objects in a fake io.last, and the
mission runs against stub vehicle/motion/localizer/route/pad hardware. pymavlink is only
needed by MavLinkIO at runtime, never by the code under test, so it is stubbed when absent.
"""
import sys
import types

import numpy as np
import pytest

try:
    import pymavlink  # noqa: F401
except ImportError:
    sys.modules.setdefault("pymavlink", types.ModuleType("pymavlink"))
    sys.modules["pymavlink"].mavutil = types.SimpleNamespace()

from drone.autonomy.core import Hardware, Motion, Pose
from drone.autonomy.energy import EnergyPolicy
from drone.autonomy.localize import Localizer
from drone.autonomy.mav_backend import MavBattery
from drone.autonomy.mission import Mission, MissionConfig
from drone.autonomy.patrol import Route
from drone.autonomy.report import Reporter
from drone.autonomy.steer import PlainSteer


class SysStatus:
    def __init__(self, battery_remaining, time_boot_ms):
        self.battery_remaining = battery_remaining
        self.time_boot_ms = time_boot_ms


class FakeIO:
    def __init__(self):
        self.last = {}
        self.boot_ms = 0


class FakeVehicle:
    period = 0.02

    def __init__(self, io):
        self.io = io
        self._t = 0.0
        self.parked = True
        self.took_off = False

    @property
    def t(self):
        return self._t

    def tick(self, cmd):
        self._t += self.period

    def take_off(self, height):
        self.parked = False
        self.took_off = True

    def land_on_dock(self):
        self.parked = True


class FakeMotion:
    def __init__(self, v, z=0.0):
        self.v, self.z = v, z

    def read(self):
        return Motion(0.0, 0.0, 0.0, 0.0, self.z, self.v.t)


class FakeDock:
    def docked(self):
        return False


class StubLocalizer(Localizer):
    def __init__(self):
        self._pose = Pose(0.0, 0.0, 0.0, 0.0, 0.0, sigma=0.0)

    def predict(self, m, dt):
        self._pose = Pose(self._pose.x, self._pose.y, m.z, self._pose.heading, m.t, self._pose.sigma)

    def correct(self, fix):
        pass

    def pose(self):
        return self._pose

    def reset(self, x=0.0, y=0.0, heading=0.0):
        self._pose = Pose(x, y, 0.0, heading, self._pose.t, 0.0)


class StubRoute(Route):
    @property
    def progress(self):
        return 0.0

    def goal(self):
        return np.array([10.0, 0.0])

    def advance(self, xy, reach):
        pass


class StubPad:
    needs_frame = False

    def find(self, frame, pose, camera):
        return None


def make_battery():
    io = FakeIO()
    v = FakeVehicle(io)
    return MavBattery(v), io, v


def make_mission(io, v):
    hw = Hardware(vehicle=v, motion=FakeMotion(v), battery=MavBattery(v), dock=FakeDock())
    loc = StubLocalizer()
    m = Mission(hw, loc, StubRoute(), PlainSteer(), EnergyPolicy(flight_time=900, cruise=5.0),
                [], StubPad(), Reporter(None), MissionConfig())
    return m, loc


def run_ticks(m, n):
    for _ in range(n):
        m.tick()


def fly_to_patrol(io, v):
    """99% battery, docked: take off and climb to patrol height. Returns (mission, loc)."""
    io.last["SYS_STATUS"] = SysStatus(99, io.boot_ms)
    m, loc = make_mission(io, v)
    run_ticks(m, 2)
    assert m.state == "TAKEOFF"
    loc._pose = Pose(0.0, 0.0, 6.5, 0.0, v.t, 0.0)
    m.hw.motion.z = 6.5
    run_ticks(m, 2)
    assert m.state == "PATROL"
    return m, loc


# --- MavBattery.level() ---

def test_level_none_without_sys_status():
    bat, _, _ = make_battery()
    assert bat.level() is None


def test_level_none_when_remaining_negative():
    bat, io, _ = make_battery()
    io.last["SYS_STATUS"] = SysStatus(-1, 0)
    assert bat.level() is None


def test_level_none_when_remaining_above_100():
    # Review follow-up on #164: a malformed or mis-scaled reading above 100 (e.g. 127)
    # is no reading either -- before this fix it read as 1.27, passing the CHARGE
    # takeoff gate and never tripping the return or emergency thresholds.
    bat, io, _ = make_battery()
    io.last["SYS_STATUS"] = SysStatus(127, 0)
    assert bat.level() is None
    io.last["SYS_STATUS"] = SysStatus(101, 0)
    assert bat.level() is None


def test_level_known_percentage():
    bat, io, _ = make_battery()
    io.last["SYS_STATUS"] = SysStatus(2, 0)
    assert bat.level() == pytest.approx(0.02)
    io.last["SYS_STATUS"] = SysStatus(80, 0)
    assert bat.level() == pytest.approx(0.8)


def test_level_none_when_stale_then_known_again():
    bat, io, _ = make_battery()
    io.last["SYS_STATUS"] = SysStatus(80, 1000)
    io.boot_ms = 1400                     # 0.4 s old: fresh
    assert bat.level() == pytest.approx(0.8)
    io.boot_ms = 10000                    # 9 s old, other messages kept the clock moving
    assert bat.level() is None
    io.last["SYS_STATUS"] = SysStatus(75, 10000)   # a fresh one arrives
    assert bat.level() == pytest.approx(0.75)


# --- Mission gating ---

def test_charge_gate_blocks_takeoff_when_unknown():
    io, v = FakeIO(), None
    v = FakeVehicle(io)
    m, _ = make_mission(io, v)
    run_ticks(m, 5)
    assert m.state == "CHARGE"
    assert not v.took_off
    io.last["SYS_STATUS"] = SysStatus(99, io.boot_ms)
    run_ticks(m, 2)
    assert m.state == "TAKEOFF"


def test_charge_gate_blocks_takeoff_when_known_low():
    io = FakeIO()
    v = FakeVehicle(io)
    io.last["SYS_STATUS"] = SysStatus(2, 0)
    m, _ = make_mission(io, v)
    run_ticks(m, 5)
    assert m.state == "CHARGE"
    assert not v.took_off


def test_airborne_unknown_returns_home_after_grace():
    io = FakeIO()
    v = FakeVehicle(io)
    m, _ = fly_to_patrol(io, v)
    del io.last["SYS_STATUS"]           # battery feed gone, link otherwise alive
    run_ticks(m, 100)                    # 2 s: inside the 5 s grace
    assert m.state == "PATROL"
    run_ticks(m, 400)                    # 8 s more: grace long over
    # it was already over home, so RETURN hands straight to LAND; the point is it came home
    assert m.state in ("RETURN", "LAND")
    assert m.log.returns.get("battery") == 1
    assert "emergency" not in m.log.returns   # return-home, not an immediate emergency descent


def test_known_low_battery_still_trips_emergency():
    io = FakeIO()
    v = FakeVehicle(io)
    m, _ = fly_to_patrol(io, v)
    io.last["SYS_STATUS"] = SysStatus(2, io.boot_ms)
    run_ticks(m, 2)
    assert m.state == "EMERGENCY"
    assert m.log.returns.get("battery") == 1
    assert m.log.returns.get("emergency") == 1
