"""pytest tests/test_mission_land_give_up.py -q -- drone/autonomy/mission.py: the pad-search
give-up check must guard the climb to search height, not just the expanding square.

In LAND with the pad not in view, the give-up check (battery <= give_up + emergency +
1.1 * z / descend / flight_time) ran only inside the expanding-square branch. Below search
height the drone climbed straight up with no check at all, so at z = 6.5 m and battery 0.07
-- already below the 0.0726 give-up threshold -- it climbed to 12 m and then could not get
back down: the 30 s descent from 12 m needs ~0.071 battery, more than the ~0.057 left after
the climb (issue #171).

No SITL or hardware: the hardware, localizer and pad are stubs; the code under test is the
real Mission.tick.
"""
from drone.autonomy.core import Command, Hardware, Motion, Pose
from drone.autonomy.energy import EnergyPolicy
from drone.autonomy.mission import Mission, MissionConfig
from drone.autonomy.report import Reporter


class _Battery:
    def __init__(self, level):
        self._level = level

    def level(self):
        return self._level

    def charging(self):
        return False


class _Vehicle:
    def __init__(self):
        self.t = 0.0
        self.period = 0.5
        self.cmds = []

    def tick(self, cmd):
        self.cmds.append(cmd)
        self.t += self.period

    def take_off(self, height):
        pass

    def land_on_dock(self):
        pass


class _Motion:
    def read(self):
        return Motion(0.0, 0.0, 0.0, None, 6.5, 0.0)


class _Localizer:
    def __init__(self, pose):
        self._pose = pose

    def reset(self, x, y, heading):
        pass

    def predict(self, m, dt):
        pass

    def correct(self, fix):
        pass

    def pose(self):
        return self._pose


class _Pad:
    needs_frame = False

    def find(self, frame, pose, camera):
        return None


class _Dock:
    def docked(self):
        return False


def _mission(battery_level, z=6.5):
    vehicle = _Vehicle()
    pose = Pose(0.0, 0.0, z, 0.0, 0.0, 0.5)
    hw = Hardware(vehicle=vehicle, motion=_Motion(), battery=_Battery(battery_level), dock=_Dock())
    energy = EnergyPolicy(flight_time=420.0, cruise=5.0)
    mission = Mission(hw, _Localizer(pose), route=None, steer=None, energy=energy,
                      detectors=[], pad=_Pad(), reporter=Reporter(), cfg=MissionConfig())
    mission.state = "LAND"
    mission.since = 0.0
    return vehicle, mission


def test_low_battery_gives_up_before_climb():
    # z = 6.5 m, battery 0.07: below the 0.0726 give-up threshold, so the drone must go
    # EMERGENCY and descend instead of climbing to the 12 m search height.
    vehicle, mission = _mission(0.07)
    mission.tick()
    assert mission.state == "EMERGENCY"
    assert mission.log.returns.get("gave_up") == 1
    assert vehicle.cmds[-1] == Command(0.0, -0.4, 0.0)


def test_enough_battery_still_climbs():
    # Battery 0.09 is above the 0.0726 threshold at z = 6.5 m: the climb goes ahead.
    vehicle, mission = _mission(0.09)
    mission.tick()
    assert mission.state == "LAND"
    assert vehicle.cmds[-1] == Command(0.0, 1.0, 0.0)
