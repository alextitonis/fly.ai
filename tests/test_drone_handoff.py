"""Hand-off of an unconfirmed sighting (drone/autonomy/team.py). No simulator: fakes for the link, the battery and the pose.

Seeds 9900-9998 are finished flight tests and are not used here.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

DRONE = Path(__file__).resolve().parents[1] / "drone"
sys.path.insert(0, str(DRONE))

from autonomy.core import Detection, GpsFix, Hardware, Motion, wrap  # noqa: E402
from autonomy.energy import EnergyPolicy  # noqa: E402
from autonomy.localize import FusedLocalizer  # noqa: E402
from autonomy.mission import Mission, MissionConfig  # noqa: E402
from autonomy.report import Reporter  # noqa: E402
from autonomy.steer import PlainSteer  # noqa: E402
from autonomy.team import (LOOK_S, PAD_KEEP, SIGHT_CLAIM_S, TeamAgent, TeamReporter, TeamRoute,  # noqa: E402
                           affords_detour)


class Clock:
    def __init__(self, t: float = 0.0):
        self.t = t


class Veh:
    period = 0.02

    def __init__(self, clock: Clock):
        self.clock = clock
        self.hold = False
        self.holds = 0
        self.hold_s = 0.0

    @property
    def t(self) -> float:
        return self.clock.t


class Batt:
    def __init__(self, level: float):
        self.level_v = level

    def level(self):
        return self.level_v


class Pose:
    def __init__(self, xy, z: float = 6.5, sigma: float = 0.0):
        self.xy = np.array(xy, float)
        self.z = z
        self.sigma = sigma


class MissionShim:
    def __init__(self, xy, battery: float, state: str = "PATROL"):
        self.pose = Pose(xy)
        self.state = state
        self.hw = type("HW", (), {"battery": Batt(battery)})()
        self.cfg = type("Cfg", (), {"reach": 1.5})()
        self.energy = EnergyPolicy(flight_time=240.0, cruise=1.2)
        self.home = np.zeros(2)


class Link:
    def __init__(self):
        self.inbox: list[dict] = []
        self.sent: list[dict] = []

    def send(self, message: dict) -> None:
        self.sent.append(message)

    def receive(self) -> list[dict]:
        out, self.inbox = self.inbox, []
        return out


def exchange(links: list[Link]) -> None:
    posted = [(i, dict(msg)) for i, lk in enumerate(links) for msg in lk.sent]
    for lk in links:
        lk.sent.clear()
    for i, msg in posted:
        for j, lk in enumerate(links):
            if j != i:
                lk.inbox.append(dict(msg))


def make_agent(me: int, xy, link: Link, clock: Clock, battery: float = 0.95, handoff: bool = True) -> TeamAgent:
    route = TeamRoute(me, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    rep = TeamReporter(Reporter(None), np.zeros(2))
    return TeamAgent(me, MissionShim(xy, battery), link, route, Veh(clock), np.zeros(2), rep, handoff=handoff)


def fleet(n: int, xys, batteries=None, handoff: bool = True):
    clock = Clock()
    links = [Link() for _ in range(n)]
    bats = batteries or [0.95] * n
    agents = [make_agent(i, xy, lk, clock, bat, handoff=handoff) for i, (xy, lk, bat) in enumerate(zip(xys, links, bats))]
    return clock, links, agents


def tick(agents) -> None:
    for a in agents:
        a.tick()


def test_affords_detour_uses_energy_and_distance_home():
    energy = EnergyPolicy(flight_time=240.0, cruise=1.2)
    here = np.zeros(2)
    home = np.zeros(2)
    near = np.array([5.0, 0.0])       # 5 m out and 5 m home
    far = np.array([120.0, 0.0])      # 120 m out and 120 m home
    assert affords_detour(energy, 0.95, here, near, home, height=6.5, sigma=0.0)
    assert energy.must_return(0.95, 240.0, 6.5, 0.0)
    assert not affords_detour(energy, 0.95, here, far, home, height=6.5, sigma=0.0)
    assert not affords_detour(energy, None, here, near, home, height=6.5)
    assert not affords_detour(energy, 0.12, here, near, home, height=6.5, sigma=0.0)


def test_single_claimer_when_two_drones_are_eligible():
    # drone 0 sees it (and must not claim its own). drone 1 is nearer than drone 2; both can afford the detour.
    clock, links, agents = fleet(3, [(0.0, 0.0), (29.0, 0.0), (5.0, 0.0)])
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 30.0, 0.0, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    tick(agents)
    holding = [i for i, a in enumerate(agents) if a.hf.holding is not None]
    assert holding == [1]
    assert agents[1].hf.holding == "0:1"
    assert agents[2].hf.holding is None
    assert agents[0].hf.holding is None
    assert agents[1].route.detour is not None
    assert agents[2].route.detour is None


def test_near_drone_with_low_battery_does_not_claim():
    clock, links, agents = fleet(3, [(0.0, 0.0), (29.0, 0.0), (5.0, 0.0)], batteries=[0.95, 0.15, 0.95])
    energy = agents[1].m.energy
    sight = np.array([30.0, 0.0])
    home = np.zeros(2)
    assert not affords_detour(energy, 0.15, np.array([29.0, 0.0]), sight, home, 6.5, 0.0)
    assert affords_detour(energy, 0.95, np.array([5.0, 0.0]), sight, home, 6.5, 0.0)
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 30.0, 0.0, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    tick(agents)
    assert agents[1].hf.holding is None
    assert agents[2].hf.holding == "0:1"


def test_claim_times_out_when_claimer_goes_home():
    clock, links, agents = fleet(3, [(0.0, 0.0), (29.0, 0.0), (5.0, 0.0)])
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 30.0, 0.0, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    tick(agents)                       # drone 1 claims; the claim goes out on the next broadcast
    assert agents[1].hf.holding == "0:1"
    clock.t = 1.0
    tick(agents)
    exchange(links)
    clock.t = 1.5
    tick(agents)                       # drone 2 hears the claim and leaves it alone
    assert agents[2].hf.holding is None
    assert 1 in agents[2].hf.claims.get("0:1", {})
    agents[1].m.state = "RETURN"       # the claimer heads home and stops claiming
    clock.t = 2.5
    tick(agents)
    assert agents[1].hf.holding is None and agents[1].route.detour is None
    links[1].sent.clear()              # that "I'm home" packet is lost; the claim has to time out
    exchange(links)                    # drone 0 is still on the link, so it has not dropped
    assert agents[2].hf.holding is None
    # just inside the window the claim still stands
    links[2].inbox.append({"id": 0, "t": 9.0, "xy": [0.0, 0.0], "z": 6.5, "state": "PATROL", "battery": 0.9,
                           "home": [0.0, 0.0], "row": 0, "done": [], "finds": [],
                           "sights": [["person", 30.0, 0.0, 0.9, "0:1"]], "claim": None, "looked": []})
    clock.t = 1.5 + SIGHT_CLAIM_S - 0.05
    tick(agents)
    assert agents[2].hf.holding is None
    clock.t = 1.5 + SIGHT_CLAIM_S + 0.05
    tick(agents)                       # link still up (the keepalive), the claim has lapsed, drone 2 takes it
    assert agents[1].hf.holding is None
    assert agents[2].hf.holding == "0:1"


def test_claim_times_out_when_the_link_drops():
    clock, links, agents = fleet(3, [(0.0, 0.0), (29.0, 0.0), (5.0, 0.0)])
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 30.0, 0.0, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    tick(agents)
    assert agents[1].hf.holding == "0:1"
    last = clock.t
    clock.t = last + SIGHT_CLAIM_S - 0.05
    for lk in links:
        lk.inbox.clear()
        lk.sent.clear()
    tick(agents)                       # quiet, but not yet for SIGHT_CLAIM_S
    assert agents[1].hf.holding == "0:1"
    clock.t = last + SIGHT_CLAIM_S
    tick(agents)                       # link stayed quiet: the claimer drops it, and nobody else takes it
    assert agents[1].hf.holding is None
    assert agents[1].route.detour is None
    assert agents[2].hf.holding is None


def test_look_reports_and_resumes_the_row():
    clock, links, agents = fleet(3, [(0.0, 0.0), (29.0, 0.0), (5.0, 0.0)])
    agents[1].route.advance(np.zeros(2), 1.5)
    row_goal = agents[1].route.goal().copy()
    row_i = agents[1].route.i
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 30.0, 0.0, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    tick(agents)
    assert agents[1].hf.holding == "0:1"
    agents[1].route.advance(np.array([30.0, 0.0]), 1.5)   # the row does not move while the detour is on
    assert agents[1].route.i == row_i
    assert not np.allclose(agents[1].route.goal(), row_goal)
    # arrived, and the look itself confirms it
    agents[1].m.pose.xy = np.array([30.0, 0.0])
    for _ in range(3):
        agents[1].rep.r.add(Detection("person", 30.0, 0.0, 0.9, clock.t, "test"))
    tick(agents)
    assert agents[1].hf.holding is None
    assert agents[1].hf.looked[-1] == ["0:1", 1]
    assert agents[1].route.detour is None
    assert np.allclose(agents[1].route.goal(), row_goal)
    assert agents[1].route.i == row_i

    # a second sighting that is not there: look, then report not confirmed
    clock2, links2, agents2 = fleet(3, [(0.0, 0.0), (29.0, 0.0), (5.0, 0.0)])
    agents2[1].route.advance(np.zeros(2), 1.5)
    goal2 = agents2[1].route.goal().copy()
    tick(agents2)
    exchange(links2)
    agents2[0].rep.r.add(Detection("animal", 30.0, 0.0, 0.4, clock2.t, "test"))
    clock2.t = 0.5
    tick(agents2)
    exchange(links2)
    tick(agents2)
    agents2[1].m.pose.xy = np.array([30.0, 0.0])
    tick(agents2)                      # start the look
    assert agents2[1].hf.looking
    clock2.t += LOOK_S
    tick(agents2)
    assert agents2[1].hf.looked[-1] == ["0:1", 0]
    assert agents2[1].route.detour is None
    assert np.allclose(agents2[1].route.goal(), goal2)


def test_handoff_off_matches_the_old_broadcast_and_rows():
    clock = Clock(2.0)
    link = Link()
    agent = make_agent(1, (5.0, 5.0), link, clock, handoff=False)
    agent.route.advance(np.array([5.0, 5.0]), 1.5)
    goal = agent.route.goal().copy()
    agent.rep.r.add(Detection("person", 12.0, 4.0, 0.9, clock.t, "test"))   # unconfirmed: one sighting
    link.inbox.append({"id": 0, "t": 1.5, "xy": [6.0, 5.0], "z": 6.5, "state": "PATROL", "battery": 0.9,
                       "row": 1, "done": [], "finds": [], "sights": [["person", 12.0, 4.0, 0.9, "0:1"]], "claim": "0:1"})
    agent.tick()
    assert agent.hf is None
    assert agent.route.detour is None
    assert np.allclose(agent.route.goal(), goal)
    assert agent.v.hold and agent.v.holds == 1          # separation is unchanged: the higher id gives way
    assert len(link.sent) == 1
    msg = link.sent[0]
    assert set(msg) == {"id", "t", "xy", "z", "state", "battery", "row", "done", "finds"}
    me_xy = agent.m.pose.xy
    assert msg == {"id": 1, "t": 2.0, "xy": [round(float(me_xy[0]), 2), round(float(me_xy[1]), 2)],
                   "z": 6.5, "state": "PATROL", "battery": 0.95, "row": agent.route.row,
                   "done": [], "finds": []}
    assert msg["finds"] == []                            # an unconfirmed sighting is not a find, and it is not offered


class Kin:
    """Straight-line stand-in for the vehicle, so a detour can be flown without MuJoCo."""

    period = 0.02

    def __init__(self):
        self._t = 0.0
        self.xy = np.zeros(2)
        self.z = 6.5
        self.heading = 0.0
        self.last = type("C", (), {"forward": 0.0, "yaw_rate": 0.0})()

    @property
    def t(self) -> float:
        return self._t

    def tick(self, cmd) -> None:
        c, s = np.cos(self.heading), np.sin(self.heading)
        self.xy = self.xy + cmd.forward * self.period * np.array([c, s])
        self.z = max(0.0, self.z + cmd.climb * self.period)
        self.heading = wrap(self.heading + cmd.yaw_rate * self.period)
        self.last = cmd
        self._t += self.period

    def land_on_dock(self) -> None:
        pass

    def take_off(self, height: float) -> None:
        self.z = height

    def crashed(self) -> bool:
        return False


class RecSteer(PlainSteer):
    def __init__(self):
        super().__init__(speed=1.2)
        self.goals = []

    def command(self, pose, goal, height):
        self.goals.append(np.array(goal, float).copy())
        return super().command(pose, goal, height)


def test_detour_goal_stays_inside_the_fence():
    v = Kin()
    route = TeamRoute(0, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    route.set_detour(np.array([80.0, 80.0]))          # well outside the fence
    cfg = MissionConfig(height=6.5, fence=(0.0, 0.0, 20.0, 20.0))
    steer = RecSteer()
    hw = Hardware(vehicle=v, motion=_Mot(v), battery=Batt(1.0), dock=_Dock(), gps=_Gps(v))
    m = Mission(hw, FusedLocalizer(), route, steer, EnergyPolicy(flight_time=10000.0, cruise=1.2), [], _Pad(), Reporter(None), cfg)
    m.loc.heading_blend = 1.0
    m.state = "PATROL"
    seen = []
    for _ in range(1500):                          # 30 s
        m.tick()
        seen.append(v.xy.copy())
    xs, ys = np.array(seen).T
    assert xs.min() >= -0.05 and ys.min() >= -0.05
    assert xs.max() <= 20.0 and ys.max() <= 20.0
    assert steer.goals, "the detour was never flown"
    goals = np.array(steer.goals)
    assert goals[:, 0].max() < 20.0 and goals[:, 1].max() < 20.0
    assert goals[:, 0].max() > 10.0                    # pulled inside, and not left at the pad
    assert not np.any(np.hypot(goals[:, 0] - 80.0, goals[:, 1] - 80.0) < 10.0)


class _Mot:
    def __init__(self, v: Kin):
        self.v = v

    def read(self) -> Motion:
        v = self.v
        return Motion(v.last.forward, 0.0, v.last.yaw_rate, v.heading, v.z, v.t)


class _Gps:
    def __init__(self, v: Kin):
        self.v = v

    def read(self):
        v = self.v
        return GpsFix(float(v.xy[0]), float(v.xy[1]), v.z, 0.4, v.t)


class _Dock:
    def docked(self) -> bool:
        return False


class _Pad:
    needs_frame = False

    def find(self, frame, pose, camera):
        return None


def _dist_to_seg(a, b, p) -> float:
    d = np.asarray(b, float) - np.asarray(a, float)
    L2 = float(np.dot(d, d))
    t = 0.0 if L2 < 1e-12 else float(np.clip(np.dot(np.asarray(p, float) - a, d) / L2, 0.0, 1.0))
    return float(np.hypot(*(np.asarray(a, float) + t * d - p)))


def test_row_and_detour_stay_clear_of_another_pad():
    """A landing drone sits on its pad and passes through every layer. The path must not cut that circle, and with
    nothing to avoid the same goal is left exactly where it was."""
    pad = np.array([10.0, 2.0])
    route = TeamRoute(1, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    route.avoid = [pad]
    route.here = np.array([0.0, 2.0])
    route.row, route.i = 0, 0
    route.points = [np.array([20.0, 2.0])]
    goal = np.asarray(route.goal(), float)
    assert _dist_to_seg(route.here, goal, pad) >= PAD_KEEP - 0.02
    route.row = None
    route.advance(np.array([0.0, 2.0]), 1.5)          # picks a row and drops points that sit on the pad
    assert route.points
    assert all(np.hypot(*(p - pad)) >= PAD_KEEP - 1e-6 for p in route.points)
    route.set_detour(np.array([20.0, 2.0]))
    bent = np.asarray(route.goal(), float)
    assert _dist_to_seg(route.here, bent, pad) >= PAD_KEEP - 0.02
    route.avoid = []
    assert np.allclose(route.goal(), [20.0, 2.0])


def test_sighting_on_a_pad_is_left_while_that_pad_is_avoided():
    pads = [np.array([0.0, 0.0]), np.array([2.0, 0.0])]
    clock, links, agents = fleet(2, [(0.0, 0.0), (6.0, 0.0)])
    agents[1].pads = pads
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 0.2, 0.2, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    clock.t = 1.0
    tick(agents)                                       # same height: the pad is not clear, so the sighting is not taken
    assert agents[1].hf.holding is None
    assert agents[1].route.detour is None
    assert agents[1].route.avoid

    clock, links, agents = fleet(2, [(0.0, 0.0), (6.0, 0.0)])
    agents[0].m.pose.z = 9.5                           # the other drone is on its own layer
    agents[1].pads = pads
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 0.2, 0.2, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    clock.t = 1.0
    tick(agents)
    assert agents[1].hf.holding == "0:1"
    assert agents[1].route.avoid == []
