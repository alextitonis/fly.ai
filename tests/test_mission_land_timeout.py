"""land_timeout (issue #159): a LAND attempt with no touchdown must climb and try again.

`MissionConfig.land_timeout` is documented as "s: no touchdown by then -> climb and try again", but on main
it had no effect: the only use reset `self.since` at 3x the timeout in the pad-not-in-view branch (a value
read nowhere else), and with the pad in view there was no check at all, so a persistent offset that never
centred kept the drone holding height until the battery hit `emergency`.

The fakes below are minimal stand-ins for core.py's interfaces (the full simulator needs MuJoCo); they drive
the mission straight into LAND so the timeout logic is exercised without flying a patrol.
"""
import numpy as np
import pytest

from drone.autonomy.core import Command, Hardware, Motion, Pose
from drone.autonomy.energy import EnergyPolicy
from drone.autonomy.mission import Mission, MissionConfig
from drone.autonomy.report import Reporter


class FakeVehicle:
    """A vehicle that only moves time on and records the last command."""

    period = 0.1

    def __init__(self):
        self.t = 0.0
        self.parked = False
        self.last_cmd = Command()
        self.take_offs = 0

    def tick(self, cmd):
        self.last_cmd = cmd
        self.t += self.period

    def land_on_dock(self):
        self.parked = True

    def take_off(self, height):
        self.parked = False
        self.take_offs += 1


class FakeMotion:
    def __init__(self, vehicle, z=2.0):
        self.vehicle = vehicle
        self.z = z

    def read(self):
        v = self.vehicle
        return Motion(0.0, 0.0, 0.0, 0.0, self.z, v.t)


class FakeLocalizer:
    """A localizer that reports exactly the pose it is told."""

    def __init__(self, vehicle, z=2.0):
        self.vehicle = vehicle
        self.x = self.y = 0.0
        self.z = z
        self.heading = 0.0

    def reset(self, x=0.0, y=0.0, heading=0.0):
        self.x, self.y, self.heading = x, y, heading

    def predict(self, m, dt):
        pass

    def correct(self, fix):
        pass

    def pose(self):
        return Pose(self.x, self.y, self.z, self.heading, self.vehicle.t, 0.0)


class FakePadFinder:
    """Returns one fixed offset forever (or None: the pad is never in view)."""

    needs_frame = False

    def __init__(self, offset):
        self.offset = None if offset is None else np.array(offset, float)

    def find(self, frame, pose, camera):
        return None if self.offset is None else self.offset.copy()


class FakeSteerer:
    def climb(self, pose, height):
        return 0.0

    def command(self, pose, goal, height):
        return Command(0.0, 0.0, 0.0)


class FakeBattery:
    def level(self):
        return 1.0

    def charging(self):
        return False


class FakeDock:
    def __init__(self, vehicle):
        self.vehicle = vehicle

    def docked(self):
        return self.vehicle.parked


class FakeRoute:
    def goal(self):
        return None

    def advance(self, here, reach):
        pass

    @property
    def progress(self):
        return 0.0


def make_mission(offset, z=2.0, land_timeout=5.0):
    vehicle = FakeVehicle()
    loc = FakeLocalizer(vehicle, z=z)
    hw = Hardware(vehicle=vehicle, motion=FakeMotion(vehicle, z=z), battery=FakeBattery(),
                  dock=FakeDock(vehicle), gps=None, down_camera=None, beacon=None)
    mission = Mission(hw, loc, FakeRoute(), FakeSteerer(), EnergyPolicy(flight_time=900.0, cruise=1.0),
                      detectors=[], pad=FakePadFinder(offset), reporter=Reporter(),
                      cfg=MissionConfig(land_timeout=land_timeout), home=np.zeros(2))
    mission.state = "LAND"
    mission.since = vehicle.t
    return mission, vehicle


def timeout_events(mission):
    return [e for e in mission.log.events if e[3] == "timeout"]


def test_pad_in_view_never_centring_times_out_and_retries():
    mission, vehicle = make_mission(offset=[0.3, 0.0])   # 0.3 m off, never inside the 0.25 m centre band
    for _ in range(10):                                  # 1 s in LAND: still trying, holding height
        mission.tick()
    assert mission.state == "LAND"
    assert mission.log.land_timeouts == 0
    assert timeout_events(mission) == []
    assert vehicle.last_cmd.climb == 0.0                 # Lander holds height while off-centre
    for _ in range(42):                                  # past land_timeout (5 s): climb and try again
        mission.tick()
    assert mission.log.land_timeouts == 1
    assert len(timeout_events(mission)) == 1
    assert timeout_events(mission)[0][1:] == ("LAND", "LAND", "timeout")
    assert vehicle.last_cmd.climb == 1.0
    assert mission.state == "LAND"
    assert vehicle.t - mission.since == pytest.approx(0.1)   # timer restarted for the new attempt
    for _ in range(10):                                  # 1 s into the new attempt: no instant re-fire
        mission.tick()
    assert mission.log.land_timeouts == 1
    assert vehicle.last_cmd.climb == 0.0
    for _ in range(41):                                  # another land_timeout with no touchdown: retry again
        mission.tick()
    assert mission.log.land_timeouts == 2


def test_pad_not_in_view_times_out_at_1x_not_3x():
    mission, vehicle = make_mission(offset=None)
    for _ in range(10):
        mission.tick()
    assert mission.log.land_timeouts == 0
    for _ in range(42):                                  # past 1x land_timeout (on main nothing happened until 3x, and even then it changed nothing)
        mission.tick()
    assert mission.log.land_timeouts == 1
    assert len(timeout_events(mission)) == 1
    assert vehicle.last_cmd.climb == 1.0
    assert mission.searching_from is None               # the search restarts from the first leg


def test_touchdown_inside_timeout_still_lands():
    mission, vehicle = make_mission(offset=[0.05, 0.0], z=0.2)   # centred, low: touchdown on the first tick
    mission.tick()
    assert mission.state == "CHARGE"
    assert mission.log.charges == 1
    assert mission.log.land_timeouts == 0
    assert vehicle.parked
