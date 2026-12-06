"""pytest tests/test_mission.py -q -- drone/autonomy/mission.py: the emergency-battery guard
must cover TAKEOFF (issue #175).

In `Mission.tick`, the emergency guard (`level <= emergency`, 0.03 by default) only fired in
PATROL, RETURN and LAND. TAKEOFF leaves only when the reported height reaches
`cfg.height - 0.4`, so a takeoff that never gets there (barometer offset, ceiling below
cfg.height, stalled climb) kept commanding climb past the emergency level until the battery
ran flat and the drone fell — CHARGE is on the dock and needs no guard, but TAKEOFF is
airborne and does.

No SITL or hardware: the real Mission is driven with minimal fakes (vehicle / motion / battery /
dock / a pad finder that never sees the pad). The battery drain mirrors SimBattery:
dt / flight_time * (1 + 0.3 * max(0, climb)). The stalled-climb vehicle ignores climb
commands (height never reported reached) but still descends when power is cut, which is
the ceiling case: the climb cannot gain altitude, the descent still works.
"""
import numpy as np
import pytest

from drone.autonomy.core import Battery, Command, Dock, Hardware, Motion, MotionSensor, Vehicle
from drone.autonomy.energy import EnergyPolicy
from drone.autonomy.land import PadFinder
from drone.autonomy.localize import FusedLocalizer
from drone.autonomy.mission import Mission, MissionConfig
from drone.autonomy.patrol import Lawnmower
from drone.autonomy.report import Reporter
from drone.autonomy.steer import PlainSteer


class ClimbingVehicle(Vehicle):
    period = 1.0

    def __init__(self, z=1.0):
        self.clock = 0.0
        self.z = z
        self.xy = np.zeros(2)
        self.heading = 0.0
        self.last_cmd = Command()
        self.parked = False

    @property
    def t(self):
        return self.clock

    def tick(self, cmd):
        self.last_cmd = cmd
        self.z = max(0.0, self.z + cmd.climb * self.period)
        self.clock += self.period

    def land_on_dock(self):
        self.parked = True

    def take_off(self, height):
        self.parked = False
        self.z = max(self.z, 0.3)


class StalledVehicle(ClimbingVehicle):
    """Climb commands never raise z; descent commands still bring it down."""

    def tick(self, cmd):
        self.last_cmd = cmd
        if cmd.climb < 0:
            self.z = max(0.0, self.z + cmd.climb * self.period)
        self.clock += self.period


class FakeMotion(MotionSensor):
    def __init__(self, v):
        self.v = v

    def read(self):
        return Motion(0.0, 0.0, 0.0, 0.0, self.v.z, self.v.t)


class FakeBattery(Battery):
    """Drain mirrors SimBattery: dt/flight_time * (1 + 0.3*max(0, climb))."""

    def __init__(self, v, flight_time, start):
        self.v, self.flight_time, self.charge = v, flight_time, start
        self.last = v.t

    def level(self):
        dt = self.v.t - self.last
        self.last = self.v.t
        if not self.v.parked:
            self.charge -= dt / self.flight_time * (1 + 0.3 * max(0.0, self.v.last_cmd.climb))
        return self.charge

    def charging(self):
        return self.v.parked


class FakeDock(Dock):
    def docked(self):
        return False


class BlindPad(PadFinder):
    needs_frame = False

    def find(self, frame, pose, camera):
        return None


def make_mission(battery_start, state, z=1.0, stalled=True):
    v = StalledVehicle(z=z) if stalled else ClimbingVehicle(z=z)
    batt = FakeBattery(v, 420.0, battery_start)
    hw = Hardware(vehicle=v, motion=FakeMotion(v), battery=batt, dock=FakeDock(),
                  gps=None, down_camera=None, radio=None, beacon=None)
    m = Mission(hw, FusedLocalizer(), Lawnmower(0, 0, 10, 10, 5.0),
                PlainSteer(), EnergyPolicy(flight_time=420.0, cruise=1.2),
                [], BlindPad(), Reporter(), MissionConfig())
    m.state = state
    m.since = v.t
    m.searching_from = None
    return m, v, batt


def test_takeoff_at_emergency_goes_emergency_and_descends():
    """Battery at the emergency level (0.03) in a stalled TAKEOFF: go EMERGENCY and
    command descent on the first tick instead of climbing. On base the mission stayed
    in TAKEOFF commanding climb +1.0 until the battery ran flat (probe: -0.14 after
    60 ticks, still climbing at z = 1.0)."""
    m, v, batt = make_mission(0.03, "TAKEOFF", z=1.0)
    m.tick()
    assert m.state == "EMERGENCY"
    assert m.log.events[-1][3] == "battery flat"
    assert m.log.returns.get("emergency") == 1
    assert v.last_cmd.climb == -m.cfg.descend   # descending this tick, not climbing


def test_takeoff_emergency_descent_lands_with_reserve():
    """The emergency descent from a stalled TAKEOFF reaches the ground with charge left:
    before the fix the climb ran the battery flat while still airborne."""
    m, v, batt = make_mission(0.05, "TAKEOFF", z=1.0)
    for _ in range(60):
        m.tick()
        if m.state == "DOWN" or batt.level() <= 0.0:
            break
    assert m.state == "DOWN"
    assert batt.level() > 0.0
    assert v.z < 0.3


def test_takeoff_with_healthy_battery_still_climbs_to_patrol():
    """Control: battery 0.20 in TAKEOFF with a working climb still reaches patrol
    height and transitions to PATROL as before."""
    m, v, batt = make_mission(0.20, "TAKEOFF", z=1.0, stalled=False)
    for _ in range(30):
        m.tick()
        if m.state == "PATROL":
            break
    assert m.state == "PATROL"
    assert v.z > m.cfg.height - 0.4


def test_patrol_emergency_guard_unchanged():
    """Control: the guard still fires in PATROL at the emergency level, as before."""
    m, v, batt = make_mission(0.03, "PATROL", z=1.0)
    m.tick()
    assert m.state == "EMERGENCY"
    assert v.last_cmd.climb == -m.cfg.descend


def test_charge_stays_unguarded():
    """Control: CHARGE is on the dock and stays unguarded — battery 0.03 does not
    trigger an emergency transition and does not launch (resume_at is 0.95)."""
    m, v, batt = make_mission(0.03, "CHARGE", z=0.0)
    for _ in range(5):
        m.tick()
    assert m.state == "CHARGE"
    assert v.last_cmd.climb == 0.0
