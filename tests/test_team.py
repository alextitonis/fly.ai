"""pytest tests/test_team.py -q -- drone/autonomy/team.py: a teammate's finds must be recorded once.

A teammate re-carries its last 10 finds twice a second, so without dedup the receiver's
TeamReporter.known grows by one entry per broadcast (7,200/hour for a single find) and the
duplicate check in TeamReporter.emit slows down linearly with it (issue #165).

No SITL or hardware: the link, mission and vehicle are stubs; the code under test is the
real TeamAgent.tick / TeamReporter.
"""
import numpy as np

from drone.autonomy.core import Detection
from drone.autonomy.report import Reporter
from drone.autonomy.team import TeamAgent, TeamReporter


class _Battery:
    def level(self):
        return 0.9


class _Pose:
    xy = np.array([0.0, 0.0])
    z = 5.0


class _Mission:
    pose = _Pose()
    state = "PATROL"
    hw = type("HW", (), {"battery": _Battery()})()


class _Vehicle:
    def __init__(self):
        self._t = 0.0
        self.hold = False
        self.holds = 0

    @property
    def t(self):
        return self._t


class _Link:
    """Returns the same teammate broadcast on every receive(), like a teammate
    re-carrying its last finds twice a second."""

    def __init__(self, msg):
        self.msg = msg

    def receive(self):
        return [dict(self.msg)]

    def send(self, message):
        pass


def _receiver(msg):
    vehicle = _Vehicle()
    rep = TeamReporter(Reporter(), np.zeros(2))
    agent = TeamAgent(2, _Mission(), _Link(msg), None, vehicle, np.zeros(2), rep)
    return vehicle, rep, agent


def _finds_msg(finds):
    return {"id": 1, "t": 0.0, "xy": [0.0, 0.0], "z": 5.0, "state": "PATROL",
            "battery": 0.9, "finds": [list(f) for f in finds]}


def _tick(agent, vehicle, n, dt=0.5):
    for _ in range(n):
        vehicle._t += dt
        agent.tick()


def test_repeated_finds_message_recorded_once():
    # One confirmed find on the sender side, carried in every broadcast.
    sender = TeamReporter(Reporter(confirm=1), np.zeros(2))
    sender.r.add(Detection(kind="fire", x=10.0, y=20.0, confidence=0.9, t=0.0, source="test"))
    assert sender.mine == [("fire", 10.0, 20.0)]

    vehicle, rep, agent = _receiver(_finds_msg(sender.mine))
    _tick(agent, vehicle, 200)          # 100 s of twice-a-second broadcasts
    assert rep.known == [("fire", 10.0, 20.0)]


def test_second_find_still_recorded():
    vehicle, rep, agent = _receiver(_finds_msg([("fire", 10.0, 20.0)]))
    _tick(agent, vehicle, 10)
    assert rep.known == [("fire", 10.0, 20.0)]

    agent.link.msg = _finds_msg([("fire", 10.0, 20.0), ("smoke", 30.0, 40.0)])
    _tick(agent, vehicle, 10)
    assert rep.known == [("fire", 10.0, 20.0), ("smoke", 30.0, 40.0)]
