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
from autonomy.team import (DETOUR_S, LOOK_S, PAD_KEEP, SIGHT_CLAIM_S, SIGHT_TTL, SightingHandoff,  # noqa: E402
                           TeamAgent, TeamReporter, TeamRoute, own_sights,
                           _around, affords_detour)
from autonomy.udp_link import DEFAULT_MAX_BYTES, UdpLink, pick_free_udp_port  # noqa: E402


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


def make_agent(me: int, xy, link: Link, clock: Clock, battery: float = 0.95, handoff: bool = True,
               row_keep: bool = False) -> TeamAgent:
    route = TeamRoute(me, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    rep = TeamReporter(Reporter(None), np.zeros(2))
    return TeamAgent(me, MissionShim(xy, battery), link, route, Veh(clock), np.zeros(2), rep, handoff=handoff,
                     row_keep=row_keep)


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
    """Rows are left where they were. Only the detour bends around another drone's pad, and with nothing to avoid
    that goal is the point itself."""
    pad = np.array([8.0, 2.0])
    route = TeamRoute(1, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    route.avoid = [pad]
    route.here = np.array([0.0, 2.0])
    route.row, route.i = 0, 0
    route.points = [np.array([20.0, 2.0])]
    assert np.allclose(route.goal(), [20.0, 2.0])     # a row is not bent
    route.row = None
    route.advance(np.array([0.0, 2.0]), 1.5)          # picking a row keeps points that sit on the pad
    assert route.points
    assert any(np.hypot(*(p - pad)) < PAD_KEEP for p in route.points)
    route.set_detour(np.array([20.0, 2.0]))
    bent = np.asarray(route.goal(), float)
    assert _dist_to_seg(route.here, bent, pad) >= PAD_KEEP - 0.02
    route.avoid = []
    assert np.allclose(route.goal(), [20.0, 2.0])


def test_detour_bend_keeps_both_legs_clear_of_the_pad():
    """A bend point on the perpendicular through the pad does not always keep both legs out of the
    keep-out: for this geometry the old unchecked fallback's second leg passed 1.88 m from the pad
    centre, inside PAD_KEEP. The bent goal must keep the leg to it and the leg on to the detour
    point both clear."""
    pad = np.array([4.81657777, 2.56509195])
    here = np.array([-9.31692845, -7.33477299])
    goal = np.array([6.6552207, 3.73772854])
    route = TeamRoute(1, -28.0, -28.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    route.avoid = [pad]
    route.here = here
    route.set_detour(goal)
    bent = np.asarray(route.goal(), float)
    assert _dist_to_seg(here, bent, pad) >= PAD_KEEP - 0.02
    assert _dist_to_seg(bent, goal, pad) >= PAD_KEEP - 0.02


def test_detour_bend_antipodal_on_the_rim_still_clears():
    # Endpoints exactly opposite on the rim: the tangent lines are parallel,
    # so the tangent-intersection fallback has no candidate and used to
    # return the unchecked perpendicular point, whose legs cut the keep-out.
    pad = np.zeros(2)
    here = np.array([PAD_KEEP, 0.0])
    goal = np.array([-PAD_KEEP, 0.0])
    bent = _around(here, goal, pad, PAD_KEEP)
    assert bent is not None
    assert _dist_to_seg(here, bent, pad) >= PAD_KEEP - 0.02
    assert _dist_to_seg(bent, goal, pad) >= PAD_KEEP - 0.02


def test_avoid_appearing_after_pick_does_not_stall_the_row():
    """avoid shows up after the row was picked (the link went quiet). The point already in the list is still the goal,
    so a drone sitting on it steps past instead of being sent to the rim and hovering there."""
    pad = np.array([10.0, 2.0])
    route = TeamRoute(1, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    route.row, route.i = 0, 0
    route.points = [np.array([10.0, 2.0]), np.array([20.0, 2.0])]
    route.here = np.array([0.0, 2.0])
    route.avoid = [pad]
    assert np.allclose(route.goal(), [10.0, 2.0])
    route.advance(np.array([10.0, 2.0]), 1.5)         # on the point, which is inside the pad
    assert route.i == 1
    assert np.allclose(route.goal(), [20.0, 2.0])


def test_row_keep_skips_a_pad_point_when_avoid_appears_after_pick():
    """The measurement path still keeps rows off pads. A point already chosen when avoid appears is skipped, not flown
    to the rim (the rim is farther than reach, so advance would otherwise stay there)."""
    pad = np.array([10.0, 2.0])
    route = TeamRoute(1, 0.0, 0.0, 28.0, 28.0, 4.0, np.zeros(2), cruise=1.2)
    route.row_keep = True
    route.now = 3.0
    route.row, route.i = 0, 0
    route.points = [np.array([10.0, 2.0]), np.array([20.0, 2.0])]
    route.here = np.array([8.0, 2.0])                 # the rim, where a bent goal would have left the drone
    route.avoid = [pad]
    route.advance(np.array([8.0, 2.0]), 1.5)
    assert route.i == 1
    assert np.allclose(route.points[route.i], [20.0, 2.0])
    goal = np.asarray(route.goal(), float)
    assert _dist_to_seg(np.array([8.0, 2.0]), goal, pad) >= PAD_KEEP - 0.02


def _keepalive(t: float, sights) -> dict:
    return {"id": 0, "t": t, "xy": [0.0, 0.0], "z": 6.5, "state": "PATROL", "battery": 0.9,
            "home": [0.0, 0.0], "row": 0, "done": [], "finds": [], "sights": sights, "claim": None, "looked": []}


def test_detour_deadline_releases_a_claim_the_drone_cannot_reach():
    """A held claim ends DETOUR_S after it was taken if the drone is still outside reach, and that drone does not take
    it again. The link stays up, so this is not the link-quiet timeout. Covers a goal the fence clipped, and a drone
    held short of the point."""
    clock, links, agents = fleet(3, [(0.0, 0.0), (40.0, 0.0), (8.0, 0.0)], batteries=[0.95, 0.05, 0.95])
    sights = [["person", 20.0, 0.0, 0.9, "0:1"]]
    tick(agents)
    exchange(links)
    agents[0].rep.r.add(Detection("person", 20.0, 0.0, 0.9, clock.t, "test"))
    clock.t = 0.5
    tick(agents)
    exchange(links)
    tick(agents)
    assert agents[2].hf.holding == "0:1"
    assert float(np.hypot(*(agents[2].m.pose.xy - np.array([20.0, 0.0])))) > agents[2].m.cfg.reach
    claim_t = clock.t
    clock.t = claim_t + DETOUR_S - 0.05
    links[2].inbox.append(_keepalive(clock.t, sights))
    tick(agents)
    assert agents[2].hf.holding == "0:1"
    assert agents[2].route.detour is not None
    clock.t = claim_t + DETOUR_S
    links[2].inbox.append(_keepalive(clock.t, sights))
    tick(agents)
    assert agents[2].hf.holding is None
    assert agents[2].route.detour is None
    assert "0:1" in agents[2].hf.passed
    assert agents[2].hf.claim_spans[-1][0] == claim_t
    clock.t += 0.5
    links[2].inbox.append(_keepalive(clock.t, sights))
    tick(agents)                              # still the nearest drone that can afford it, and it does not take it again
    assert agents[2].hf.holding is None
    assert agents[2].route.detour is None


def test_handoff_broadcast_fits_the_udp_limit():
    """A full hand-off broadcast (sights, claim, looked, finds, done) stays inside UdpLink's 1400-byte packet."""
    clock = Clock(12.0)
    link = Link()
    agent = make_agent(1, (5.0, 5.0), link, clock)
    for i in range(12):
        x = float(i * 10)
        for _ in range(3):
            agent.rep.r.add(Detection("person", x, 1.0, 0.99, clock.t, "test"))
        agent.rep.r.add(Detection("animal", x, 40.0, 0.999, clock.t, "test"))
    agent.hf.looked = [[f"0:{i}", i % 2] for i in range(8)]
    agent.hf.holding = "0:99"
    agent.hf.job = {"sid": "0:99", "kind": "person", "xy": np.array([12.0, 5.0]), "src": 0}
    agent.hf.held_from = clock.t
    agent.hf.claims.setdefault("0:99", {})[1] = clock.t
    agent.route.just_done = [(i, 1000.0 + i) for i in range(8)]
    agent.route.advance(np.array([5.0, 5.0]), 1.5)
    link.inbox.append(_keepalive(clock.t, []))
    agent.tick()
    assert link.sent, "the broadcast was not sent"
    msg = link.sent[-1]
    assert msg["sights"] and msg["finds"] and msg["looked"] and msg["done"] and msg["claim"]
    udp = UdpLink(port=pick_free_udp_port(), origin="drone-1", clock=lambda: clock.t, max_bytes=DEFAULT_MAX_BYTES,
                  where=lambda: (5.0, 5.0))
    try:
        raw = udp._encode(msg)
        assert raw is not None
        assert udp.oversize_dropped == 0
        assert len(raw) <= DEFAULT_MAX_BYTES
    finally:
        udp.close()


def test_row_stays_clear_of_a_pad_while_the_link_is_down():
    """Link quiet: a patrol row uses the same pad clearance a detour already does.

    Seed 10002 with hand-off on and the link down from 300 s to 600 s came to 0.74 m at 436 s: drone 1 was on its row
    over drone 2's pad while drone 2 landed through that layer. Neither was on a detour, so the detour's keep-out never
    applied, and the hold did not either (the link was quiet). A drone on the pad, at any height, stays at least 1 m
    from this leg. With the other drone heard on its own layer, the row is not bent.
    """
    pad = np.array([10.0, 2.0])
    pads = [np.zeros(2), pad]
    here = np.array([0.0, 2.0])
    clock = Clock(400.0)
    link = Link()
    agent = make_agent(0, here, link, clock, handoff=True)
    agent.pads = [p.copy() for p in pads]
    agent.route.row, agent.route.i = 0, 0
    agent.route.points = [np.array([20.0, 2.0])]
    agent.tick()                                          # no message: every other pad may have someone climbing through
    assert agent.route.avoid
    assert agent.route.detour is None
    agent.route.advance(here, 1.5)
    goal = np.asarray(agent.route.goal(), float)
    assert _dist_to_seg(here, goal, pad) >= PAD_KEEP - 0.02
    assert _dist_to_seg(here, goal, pad) >= 1.0

    # the point itself is on the pad: skip it, or the bend stops on the rim and the row never advances
    agent.route.row, agent.route.i = 0, 0
    agent.route.points = [pad.copy(), np.array([20.0, 2.0])]
    agent.route.here = np.array([8.0, 2.0])
    agent.route.advance(np.array([8.0, 2.0]), 1.5)
    assert agent.route.i == 1
    goal = np.asarray(agent.route.goal(), float)
    assert _dist_to_seg(np.array([8.0, 2.0]), goal, pad) >= PAD_KEEP - 0.02

    # a detour across the same pad, link still quiet, stays clear too
    agent.route.set_detour(np.array([20.0, 2.0]))
    bent = np.asarray(agent.route.goal(), float)
    assert _dist_to_seg(agent.route.here, bent, pad) >= PAD_KEEP - 0.02

    # the other drone is on its own layer: the pad is empty at this height, and the row is the row
    clock2 = Clock(10.0)
    link2 = Link()
    agent2 = make_agent(0, here, link2, clock2, handoff=True)
    agent2.pads = [p.copy() for p in pads]
    agent2.route.row, agent2.route.i = 0, 0
    agent2.route.points = [np.array([20.0, 2.0])]
    link2.inbox.append({"id": 1, "t": 10.0, "xy": [10.0, 14.0], "z": 9.5, "state": "PATROL", "battery": 0.8,
                        "home": [10.0, 2.0], "row": 3, "done": [], "finds": []})
    agent2.tick()
    assert agent2.route.avoid == []
    agent2.route.advance(here, 1.5)
    assert np.allclose(agent2.route.goal(), [20.0, 2.0])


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


def test_rebroadcast_sighting_expires_at_sight_ttl_not_twice_it():
    hf = SightingHandoff(1)
    # last seen at t=0, rebroadcast every few seconds with its age: still offered at 29.5, gone after the TTL
    for t in (0.0, 10.0, 20.0, 29.5):
        hf.hear({"id": 0, "t": t, "sights": [["person", 1.0, 2.0, 0.9, "0:1", t]]}, t)
    hf._expire(29.5)
    assert "0:1" in hf.open
    hf._expire(SIGHT_TTL + 0.5)
    assert "0:1" not in hf.open            # not claimable at 45 s, and not kept to ~60 s
    # seen again (age back to 0): a fresh offer lives its full TTL
    hf.hear({"id": 0, "t": 40.0, "sights": [["person", 1.0, 2.0, 0.9, "0:1", 0.0]]}, 40.0)
    hf._expire(40.0 + SIGHT_TTL - 0.5)
    assert "0:1" in hf.open
    # a legacy 5-item broadcast still works, ageing from when it was heard
    hf.hear({"id": 0, "t": 50.0, "sights": [["person", 1.0, 2.0, 0.9, "0:2"]]}, 50.0)
    hf._expire(50.0 + SIGHT_TTL - 0.5)
    assert "0:2" in hf.open


def test_own_sights_carries_the_sighting_age():
    import types
    reporter = types.SimpleNamespace(r=types.SimpleNamespace(
        confirm=3, finds=[{"sightings": 1, "last_t": 4.0, "id": 7, "kind": "person",
                           "x": 1.0, "y": 2.0, "confidence": 0.9}]))
    rows = own_sights(0, reporter, np.zeros(2), 10.0, set())
    assert rows == [["person", 1.0, 2.0, 0.9, "0:7", 6.0]]


def test_reordered_older_broadcast_does_not_rewind_peer_or_row_claim():
    clock, links, agents = fleet(2, [(0.0, 0.0), (6.0, 0.0)])
    newer = {"id": 0, "t": 10.0, "xy": [20.0, 20.0], "z": 6.5, "state": "CHARGE", "battery": 0.9,
             "home": [0.0, 0.0], "row": None, "done": [], "finds": [], "sights": [], "claim": None, "looked": []}
    older = {**newer, "t": 9.5, "xy": [1.0, 1.0], "state": "PATROL", "row": 3}
    links[1].inbox.append(newer)
    clock.t = 10.1
    agents[1].tick()
    assert agents[1].peers[0]["state"] == "CHARGE"
    links[1].inbox.append(older)                           # UDP delivered the older packet second
    clock.t = 10.4
    agents[1].tick()
    assert agents[1].peers[0]["state"] == "CHARGE"         # not rewound to the stale PATROL position
    assert agents[1].peers[0]["xy"] == [20.0, 20.0]
    assert agents[1].peers[0]["heard"] == 10.1             # freshness not refreshed by the stale packet
    assert 3 not in agents[1].route.claims                 # nor is its row claim revived for CLAIM_S
    assert agents[1].hf.last_rx == 10.1
    links[1].inbox.append({**newer, "state": "PATROL", "row": 3})   # an exact duplicate is dropped too
    clock.t = 10.9
    agents[1].tick()
    assert agents[1].peers[0]["heard"] == 10.1
    assert 3 not in agents[1].route.claims
