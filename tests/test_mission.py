"""pytest tests/test_mission.py -q -- drone/autonomy/mission.py: the LAND climb to search height
must not bypass the pad-search give-up battery check (issue #171).

In `Mission.tick`, the give-up check (`level <= give_up + emergency + 1.1 * z / descend / flight_time`)
only ran inside the expanding-square search branch. When the pad was not in view and the drone was
below `search_height` with `searching_from is None`, LAND climbed straight up with no give-up check
at all — the only battery check on that path was the flat `emergency` level. With the defaults
(emergency=0.03, give_up=0, descend=0.4, search_height=12) and a 420 s flight time, a drone at
z = 6.5 m and battery 0.07 is already below the give-up threshold (0.0726) and should give up and
descend; instead it climbed to 12 m and the emergency descent from there ran the battery flat
before touchdown (z = 2.3 m when the charge hit zero in the probe).

No SITL or hardware: the real Mission is driven with minimal fakes (vehicle / motion / battery /
dock / a pad finder that never sees the pad). The battery drain mirrors SimBattery:
dt / flight_time * (1 + 0.3 * max(0, climb)).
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


class FakeVehicle(Vehicle):
    period = 1.0

    def __init__(self, z=6.5):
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


def make_mission(battery_start, z=6.5):
    v = FakeVehicle(z=z)
    batt = FakeBattery(v, 420.0, battery_start)
    hw = Hardware(vehicle=v, motion=FakeMotion(v), battery=batt, dock=FakeDock(),
                  gps=None, down_camera=None, radio=None, beacon=None)
    m = Mission(hw, FusedLocalizer(), Lawnmower(0, 0, 10, 10, 5.0),
                PlainSteer(), EnergyPolicy(flight_time=420.0, cruise=1.2),
                [], BlindPad(), Reporter(), MissionConfig())
    m.state = "LAND"
    m.since = v.t
    m.searching_from = None
    return m, v, batt


def test_land_climb_gives_up_below_search_height():
    """Battery 0.07 at z = 6.5 m is below the give-up threshold (0.0726): give up and
    descend instead of climbing to the 12 m search height."""
    m, v, batt = make_mission(0.07, z=6.5)
    m.tick()
    assert m.state == "EMERGENCY"
    assert m.log.events[-1][3] == "pad not found"
    assert m.log.returns.get("gave_up") == 1
    assert v.last_cmd.climb == -m.cfg.descend   # descending this tick, not climbing
    assert v.z < 6.5


def test_land_give_up_lands_with_reserve():
    """The give-up descent from 6.5 m reaches the ground with charge left:
    before the fix the climb to 12 m left the battery flat at z = 2.3 m."""
    m, v, batt = make_mission(0.07, z=6.5)
    for _ in range(300):
        m.tick()
        if m.state == "DOWN" or batt.level() <= 0.0:
            break
    assert m.state == "DOWN"
    assert batt.level() > 0.0
    assert v.z < 0.3


def test_land_climb_proceeds_with_healthy_battery():
    """Control: battery 0.20 is above the threshold at every height, so the climb
    to search height and the sideways search still happen as before."""
    m, v, batt = make_mission(0.20, z=6.5)
    for _ in range(8):
        m.tick()
    assert m.state == "LAND"
    assert m.searching_from is not None
    assert v.z >= m.cfg.search_height - 0.5
