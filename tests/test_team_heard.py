"""pytest tests/test_team_heard.py -q -- drone/autonomy/team.py: row indexes from a teammate's
message must stay inside this drone's own rows (issue #167).

TeamRoute.heard trusted the row indexes in a teammate's message, but a teammate may fly a
different area or swath, so its rows need not be ours: a `done` row outside our range raised
IndexError inside TeamAgent.tick (which has no guard), and a negative row wrapped around and
silently marked our last row done, dropping it to the back of the pick order without anyone
having flown it. A `row` claim outside our range was likewise recorded as a bogus claim.

No SITL or hardware: the link, mission and vehicle are stubs; the code under test is the
real TeamRoute.heard / TeamAgent.tick.
"""
import numpy as np

from drone.autonomy.team import TeamAgent, TeamRoute


def _route():
    # y0=0, y1=20, swath=5 -> rows at 2.5, 7.5, 12.5, 17.5 (4 rows)
    return TeamRoute(2, 0, 0, 10, 20, 5, np.zeros(2))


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
    """Returns the same teammate broadcast on every receive()."""

    def __init__(self, msg):
        self.msg = msg

    def receive(self):
        return [dict(self.msg)]

    def send(self, message):
        pass


def _bad_done_msg():
    return {"id": 1, "t": 0.0, "xy": [0.0, 0.0], "z": 5.0, "state": "PATROL",
            "battery": 0.9, "done": [[99, 10.0], [-1, 10.0], [0, 10.0]]}


def test_heard_ignores_done_rows_outside_own_range():
    route = _route()
    route.heard(_bad_done_msg(), 10.0)
    assert route.last_done[0] == 10.0          # the valid entry in the same message still lands
    assert list(route.last_done[1:]) == [-1e9] * 3   # row -1 must not wrap onto the last row


def test_heard_ignores_row_claim_outside_own_range():
    route = _route()
    route.heard({"id": 1, "row": 99}, 10.0)
    route.heard({"id": 1, "row": -1}, 10.0)
    assert route.claims == {}
    route.heard({"id": 1, "row": 1}, 10.0)
    assert route.claims == {1: (1, 10.0)}      # a valid claim still lands


def test_bad_done_rows_do_not_crash_tick():
    # The crash in #167 happened inside TeamAgent.tick, which has no guard around heard().
    route = _route()
    vehicle = _Vehicle()
    agent = TeamAgent(2, _Mission(), _Link(_bad_done_msg()), route, vehicle, np.zeros(2), None)
    for _ in range(10):
        vehicle._t += 0.5
        agent.tick()
    assert route.last_done[0] == 10.0
    assert list(route.last_done[1:]) == [-1e9] * 3
