"""pytest tests/test_team_apart.py -q -- drone/autonomy/team.py: a patrol/return
drone must hold when a taking-off or landing peer crosses its height layer,
whatever the peer's id (issue #197).

TeamAgent.tick only let a PATROL/RETURN drone hold against a lower-id peer, and
a hold only zeroes forward speed - it cannot pause a climb or descent. So when
the higher-id drone took off through the lower-id drone's layer, neither held:
the climber was excluded by its own state, the patrol drone by id order. The
fix lets a patrol/return drone hold for a TAKEOFF/LAND peer of any id, so at
least one of the two holds while the peer crosses the layer.

No SITL or hardware: TeamAgent is driven with fake mission/vehicle/link.
"""
import numpy as np

from drone.autonomy.core import Pose
from drone.autonomy.team import TeamAgent, TeamVehicle


class FakeVehicle:
    period = 0.02

    def __init__(self):
        self._t = 0.0

    @property
    def t(self):
        return self._t

    def tick(self, cmd):
        self._t += self.period

    def land_on_dock(self):
        pass

    def take_off(self, height):
        pass


class FakeBattery:
    def level(self):
        return 0.9

    def charging(self):
        return False


class FakeHW:
    def __init__(self):
        self.battery = FakeBattery()


class FakeMission:
    def __init__(self, state, x, y, z):
        self.state = state
        self.pose = Pose(x, y, z, 0.0, 0.0)
        self.hw = FakeHW()


class FakeLink:
    def __init__(self, msgs):
        self._msgs = msgs

    def send(self, message):
        pass

    def receive(self):
        msgs, self._msgs = self._msgs, []
        return msgs


def make_agent(me, state, peer_msgs):
    tv = TeamVehicle(FakeVehicle())
    m = FakeMission(state, 0.0, 0.0, 6.5)
    agent = TeamAgent(me, m, FakeLink(peer_msgs), None, tv, np.array([0.0, 0.0]), None)
    return agent, tv


def peer(pid, state, x=1.0, y=0.0, z=6.5):
    return {"id": pid, "t": 0.0, "xy": [x, y], "z": z, "state": state, "battery": 0.9}


def holds(me, state, peer_msg):
    agent, tv = make_agent(me, state, [peer_msg])
    agent.tick()
    return tv.hold


def test_patrol_holds_for_higher_id_takeoff_peer():
    # On unpatched code this is False: the climber is excluded by its own
    # state, the patrol drone by id order.
    assert holds(0, "PATROL", peer(1, "TAKEOFF"))


def test_patrol_holds_for_higher_id_land_peer():
    # Same gap for a higher-id drone landing through the patrol layer.
    assert holds(0, "PATROL", peer(1, "LAND"))


def test_return_holds_for_takeoff_peer():
    assert holds(0, "RETURN", peer(1, "TAKEOFF"))


def test_patrol_still_holds_for_lower_id_takeoff_peer():
    # The direction that already worked: reversed ids held before the fix.
    assert holds(1, "PATROL", peer(0, "TAKEOFF"))


def test_no_hold_for_distant_takeoff_peer():
    assert not holds(0, "PATROL", peer(1, "TAKEOFF", x=10.0))


def test_no_hold_for_higher_id_patrol_peer():
    # Id order is unchanged for PATROL/RETURN peers: the lower id still gives
    # way to the higher id, it does not hold for it.
    assert not holds(0, "PATROL", peer(1, "PATROL"))
