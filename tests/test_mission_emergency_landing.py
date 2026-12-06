"""pytest tests/test_mission_emergency_landing.py -q -- drone/autonomy/mission.py: in EMERGENCY the mission
descended, and as soon as the estimated pose p.z < 0.3 it called v.land_on_dock() and unconditionally moved
to DOWN, where the command stays zero forever — but both vehicle implementations refuse to land from the
local/true height above 0.6 m, so a 0.3+ m height-estimate error left the drone airborne in DOWN, hovering
forever (issue #219).

land_on_dock() now returns whether it actually parked, and the mission stays in EMERGENCY, still
descending, until the vehicle confirms.
"""
import numpy as np

from drone.autonomy.core import Command, Hardware, Motion, Pose
from drone.autonomy.mission import Mission, MissionConfig
from drone.autonomy.team import TeamVehicle


class _FakeVehicle:
    """A vehicle whose land_on_dock() answers as told, like a Mav/Sim vehicle refusing above 0.6 m."""

    period = 0.02

    def __init__(self, land_result):
        self._t = 0.0
        self.land_result = land_result
        self.land_calls = 0
        self.parked = False
        self.last_cmd = None

    @property
    def t(self):
        return self._t

    def tick(self, cmd):
        self.last_cmd = cmd
        self._t += self.period

    def land_on_dock(self):
        self.land_calls += 1
        self.parked = self.land_result
        return self.land_result

    def take_off(self, height):
        pass

    def crashed(self):
        return False


class _FakeLocalizer:
    def __init__(self, pose):
        self._pose = pose

    def predict(self, m, dt):
        pass

    def correct(self, fix):
        pass

    def correct_xy(self, x, y):
        return False

    def reset(self, x, y, heading):
        pass

    def pose(self):
        return self._pose


class _FakeMotion:
    def read(self):
        return Motion(0.0, 0.0, 0.0, 0.0, 0.29, 0.0)


class _FakeBattery:
    def level(self):
        return 0.02

    def charging(self):
        return False


class _FakeDock:
    def docked(self):
        return False


class _FakeReporter:
    def log(self, *args, **kwargs):
        pass

    def take_new(self):
        return []

    def add(self, f):
        pass


def _mission(land_result):
    v = _FakeVehicle(land_result)
    hw = Hardware(vehicle=v, motion=_FakeMotion(), battery=_FakeBattery(), dock=_FakeDock())
    loc = _FakeLocalizer(Pose(0.0, 0.0, 0.29, 0.0, 0.0))
    m = Mission(hw, loc, None, None, None, [], None, _FakeReporter(), MissionConfig())
    m.state = "EMERGENCY"
    return m, v


def test_emergency_keeps_descending_when_land_on_dock_refuses():
    # Estimated z 0.29 is below the 0.3 trigger, but the vehicle refuses (true height above 0.6):
    # on base the mission went DOWN here and hovered forever on zero commands.
    m, v = _mission(land_result=False)
    for _ in range(3):
        m.tick()
    assert m.state == "EMERGENCY"
    assert v.land_calls == 3
    assert v.last_cmd == Command(0.0, -MissionConfig().descend, 0.0)
    assert v.parked is False


def test_emergency_goes_down_once_land_on_dock_confirms():
    m, v = _mission(land_result=True)
    m.tick()
    assert m.state == "DOWN"
    assert v.land_calls == 1
    assert v.parked is True


def test_team_vehicle_forwards_whether_it_parked():
    assert TeamVehicle(_FakeVehicle(True)).land_on_dock() is True
    assert TeamVehicle(_FakeVehicle(False)).land_on_dock() is False
