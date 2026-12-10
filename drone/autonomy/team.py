"""Several drones that talk and act together (PLAN 7g, 12-02). All ours, nothing of the connectome.

What they share, twice a second over a Link: where each is (in the dock station's frame), height, state, battery, the
patrol row it is flying, rows it has finished, and finds it has reported.
What they do with it:
  rows      TeamRoute: the patrol area as rows. A drone picks the row that has gone longest unvisited, by anyone, that no
            other drone has claimed (a claim lapses CLAIM_S after it was last heard). One going home stops claiming, so
            the rest spread over its rows by themselves; with the link down each falls back to its own ledger.
  apart     Each flies its own height layer, and TeamVehicle holds position (no forward speed) when another drone it has
            heard is within APART m across and LAYER_GAP m up or down, the higher id giving way.
  finds     a find a teammate already reported (same kind, within report.Reporter.MERGE) is not reported again.
  launches  a fleet takes off staggered by (flight + charge) / n so someone is usually out.
Each drone has its own pad on a dock station (pads PAD_GAP m apart). One pad shared in turns would keep three drones
waiting on one charger, so it was dropped.

The simulator side (SimBus, SimLink) and the fleet runner are in run_team.py's terms: one copy of the same seeded world
per drone, stepped in lockstep, so trees and the people and animals' moves are identical in every copy.
"""
from __future__ import annotations

import numpy as np

from .core import Command, Link, Vehicle
from .patrol import Route
from .report import Reporter

CLAIM_S = 8.0       # s: a teammate's row claim lapses this long after it was last heard
APART = 3.0         # m across: closer than this, at a similar height, one of the two holds
LAYER_GAP = 1.2     # m up or down that counts as a similar height
PAD_GAP = 2.0       # m between pads on the dock station
LAYER = 1.5         # m between drones' patrol heights
CLEAR_STATION = 4.0 # m: the sim keeps trees at least this far off the station's first pad (run_team.py)


def pad_offsets(n: int) -> list[np.ndarray]:
    """Pads on the station, from the station's origin (the first pad). Square shells: shell m adds (m, 0), (0, m),
    (m, 1), (1, m), ... (m, m), so the first six are the old (0,0) (1,0) (0,1) (1,1) (2,0) (0,2) in that order and a
    bigger fleet keeps going instead of running off a fixed list (#199)."""
    if n < 1:
        raise ValueError(f"a fleet needs at least one drone, not {n}")
    grid, m = [(0, 0)], 1
    while len(grid) < n:
        grid += [(m, 0), (0, m)] + [p for i in range(1, m) for p in ((m, i), (i, m))] + [(m, m)]
        m += 1
    return [PAD_GAP * np.array(grid[i], float) for i in range(n)]


def station_clear(offsets: list[np.ndarray]) -> float:
    """How far the sim keeps trees off the station's first pad: CLEAR_STATION, or PAD_GAP past the farthest pad, whichever is
    more, so every pad has at least a solo pad's clearing (5-6 pads sit 4 m out, on the edge of the old 4 m clearing, #387)."""
    return max(CLEAR_STATION, max(float(np.hypot(*o)) for o in offsets) + PAD_GAP)


class SimBus:
    """The air between simulated drones: a broadcast arrives after `delay` s, is lost with chance `loss`, and only within
    `reach` m (sender where it sent, receiver where it is). `down` = (t0, t1): no message gets through then."""

    def __init__(self, seed: int, delay: float = 0.5, loss: float = 0.1, reach: float = 60.0, down: tuple | None = None):
        self.rng = np.random.default_rng(seed + 53000)
        self.delay, self.loss, self.reach, self.down = delay, loss, reach, down
        self.queue: list[tuple] = []           # (deliver_t, sender, sender_xy, message)
        self.sent = self.lost = 0

    def post(self, sender: int, t: float, xy: np.ndarray, message: dict) -> None:
        self.sent += 1
        self.queue.append((t + self.delay, sender, np.asarray(xy, float).copy(), message, set()))

    def collect(self, me: int, t: float, xy: np.ndarray) -> list[dict]:
        """Messages due for drone `me` now; each message is tried once per receiver."""
        out = []
        for due, sender, sxy, msg, seen in self.queue:
            if due > t or sender == me or me in seen:
                continue
            seen.add(me)
            blocked = self.down is not None and self.down[0] <= due < self.down[1]
            if blocked or np.hypot(*(np.asarray(xy) - sxy)) > self.reach or self.rng.random() < self.loss:
                self.lost += 1
            else:
                out.append(msg)
        self.queue = [q for q in self.queue if q[0] > t - 5.0]      # old messages: everyone has had their chance
        return out


class SimLink(Link):
    """One drone's radio on a SimBus. `where` gives its true position in the station frame (for range only)."""

    def __init__(self, bus: SimBus, me: int, clock, where):
        self.bus, self.me, self.clock, self.where = bus, me, clock, where

    def send(self, message: dict) -> None:
        self.bus.post(self.me, self.clock(), self.where(), message)

    def receive(self) -> list[dict]:
        return self.bus.collect(self.me, self.clock(), self.where())


class TeamRoute(Route):
    """The patrol area as rows, shared: last visit of each row and teammates' claims. Works in the station frame; the
    mission's own frame is its pad's, `offset` from the station's origin."""

    def __init__(self, me: int, x0: float, y0: float, x1: float, y1: float, swath: float, offset: np.ndarray, step: float = 4.0, cruise: float = 1.2):
        self.me, self.offset, self.step, self.cruise = me, np.asarray(offset, float), step, cruise
        self.x0, self.x1 = x0, x1
        hi = max(y0, y1)
        self.rows = list(np.arange(min(y0, y1) + swath / 2, hi, swath))
        if not self.rows:                              # narrower than half a swath: one centred row covers it (#380)
            self.rows = [(min(y0, y1) + hi) / 2]
        elif self.rows[-1] + swath / 2 < hi - 1e-9:    # the far-edge strip no row reaches, as in Lawnmower (#380)
            if hi - (self.rows[-1] + swath / 2) < swath / 4:   # a sliver strip: move the last row to the far edge
                self.rows[-1] = hi - swath / 2                 # instead of flying a near-duplicate row for it
            else:
                self.rows.append(hi - swath / 2)
        self.last_done = np.full(len(self.rows), -1e9)
        self.claims: dict[int, tuple[int, float]] = {}      # row -> (drone, heard at)
        self.row: int | None = None
        self.points: list[np.ndarray] = []
        self.i = 0
        self.done_rows = 0
        self.now = 0.0
        self.just_done: list[tuple[int, float]] = []

    # teammates' news
    def heard(self, msg: dict, t: float) -> None:
        if msg.get("row") is not None:
            self.claims[int(msg["row"])] = (int(msg["id"]), t)
        for r, when in msg.get("done", []):
            self.last_done[int(r)] = max(self.last_done[int(r)], float(when))

    def _claimed_by_other(self, r: int) -> bool:
        c = self.claims.get(r)
        return c is not None and c[0] != self.me and self.now - c[1] < CLAIM_S

    def _pick(self, here: np.ndarray) -> None:
        best, best_score = None, -1e18
        for r, y in enumerate(self.rows):
            if self._claimed_by_other(r):
                continue
            ends = [np.array([self.x0, y]), np.array([self.x1, y])]
            d = min(np.hypot(*(e - here)) for e in ends)
            score = min(self.now - self.last_done[r], 1e6) - d / self.cruise          # longest unvisited, less the trip to it
            if score > best_score:
                best, best_score = r, score
        if best is None:                                     # everything claimed: the stalest row anyway
            best = int(np.argmin(self.last_done))
        y = self.rows[best]
        a, b = (self.x0, self.x1) if abs(here[0] - self.x0) <= abs(here[0] - self.x1) else (self.x1, self.x0)
        xs = np.arange(a, b + (1e-6 if b > a else -1e-6), self.step if b > a else -self.step)
        xs = np.append(xs, b) if abs(xs[-1] - b) > 1e-6 else xs
        self.row, self.points, self.i = best, [np.array([x, y]) for x in xs], 0

    def goal(self) -> np.ndarray | None:
        if self.row is None:
            return None if not self.rows else self.offset_goal(np.array([self.x0, self.rows[0]]))
        return self.offset_goal(self.points[self.i])

    def offset_goal(self, g: np.ndarray) -> np.ndarray:
        return g - self.offset

    def advance(self, here: np.ndarray, reach: float) -> None:
        here = np.asarray(here, float) + self.offset
        if self.row is None:
            self._pick(here)
            return
        if np.hypot(*(self.points[self.i] - here)) < reach:
            self.i += 1
            if self.i >= len(self.points):
                self.last_done[self.row] = self.now
                self.just_done.append((self.row, self.now))
                self.done_rows += 1
                self._pick(here)

    def leave(self) -> None:
        """Going home: stop claiming the row (it stays half done; whoever takes it flies it whole)."""
        self.row, self.points, self.i = None, [], 0

    @property
    def progress(self) -> float:
        return self.done_rows / max(len(self.rows), 1)

    def remaining_length(self, here: np.ndarray) -> float:
        g = self.goal()
        return 0.0 if g is None else float(np.hypot(*(g - here)))


class TeamVehicle(Vehicle):
    """The drone's vehicle with a hold: while `hold` is set, no forward speed (it hovers, climbs and turns as told)."""

    def __init__(self, inner: Vehicle):
        self.inner, self.hold, self.holds, self.hold_s = inner, False, 0, 0.0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    @property
    def t(self) -> float:
        return self.inner.t

    def tick(self, cmd: Command) -> None:
        if self.hold and cmd.forward != 0.0:
            cmd = Command(0.0, cmd.climb, cmd.yaw_rate)
            self.hold_s += self.inner.period
        self.inner.tick(cmd)

    def land_on_dock(self) -> None:
        self.inner.land_on_dock()

    def take_off(self, height: float) -> None:
        self.inner.take_off(height)

    def crashed(self) -> bool:
        return self.inner.crashed()


class TeamReporter:
    """Keeps a teammate-reported find from being reported again. Wraps a Reporter's _emit by checking `known` first."""

    def __init__(self, reporter: Reporter, offset: np.ndarray):
        self.r, self.offset = reporter, np.asarray(offset, float)
        self.known: list[tuple[str, float, float]] = []      # (kind, x, y) station frame, from teammates
        self.dups = 0
        inner = reporter._emit

        def emit(f: dict) -> None:
            sx, sy = f["x"] + self.offset[0], f["y"] + self.offset[1]
            m = reporter.merge.get(f["kind"], 4.0)
            if any(k == f["kind"] and np.hypot(sx - x, sy - y) < m for k, x, y in self.known):
                self.dups += 1
                f["dup"] = True
                return
            inner(f)
            self.mine.append((f["kind"], sx, sy))

        self.mine: list[tuple[str, float, float]] = []
        reporter._emit = emit


class TeamAgent:
    """One drone's teamwork, run each tick beside its Mission: read the link, update the row ledger and known finds,
    decide whether to hold, and say its own news twice a second."""

    def __init__(self, me: int, mission, link: Link | None, route: TeamRoute | None, vehicle: TeamVehicle, offset: np.ndarray,
                 reporter: TeamReporter | None, every: float = 0.5):
        self.me, self.m, self.link, self.route, self.v = me, mission, link, route, vehicle
        self.offset, self.rep, self.every = np.asarray(offset, float), reporter, every
        self.next = 0.0
        self.peers: dict[int, dict] = {}                    # id -> last message, with "heard" time
        self.sent_finds = 0

    def tick(self) -> None:
        t = self.v.t
        if self.route is not None:
            self.route.now = t
        if self.link is not None:
            for msg in self.link.receive():
                self.peers[int(msg["id"])] = {**msg, "heard": t}
                if self.route is not None:
                    self.route.heard(msg, t)
                if self.rep is not None:
                    for f in msg.get("finds", []):
                        f = tuple(f)
                        if f not in self.rep.known:      # teammates re-carry their last 10 finds twice a second:
                            self.rep.known.append(f)     # a find already told is recorded once, not once per broadcast
        p = self.m.pose
        me_xy = p.xy + self.offset
        hold = False
        if self.m.state in ("PATROL", "RETURN"):
            for pid, q in self.peers.items():
                if pid < self.me and t - q["heard"] < 2.0 and q["state"] in ("PATROL", "RETURN", "TAKEOFF", "LAND"):
                    if np.hypot(*(me_xy - np.array(q["xy"]))) < APART and abs(p.z - q["z"]) < LAYER_GAP:
                        hold = True
        if hold and not self.v.hold:
            self.v.holds += 1
        self.v.hold = hold
        if self.route is not None and self.m.state != "PATROL" and self.route.row is not None:
            self.route.leave()
        if self.link is not None and t >= self.next:
            self.next = t + self.every
            lvl = self.m.hw.battery.level()
            msg = {"id": self.me, "t": round(t, 2), "xy": [round(float(me_xy[0]), 2), round(float(me_xy[1]), 2)], "z": round(p.z, 2),
                   "state": self.m.state, "battery": round(lvl, 3) if lvl is not None else None}
            if self.route is not None:
                msg["row"] = self.route.row if self.m.state == "PATROL" else None
                msg["done"] = [[r, round(w, 1)] for r, w in self.route.just_done[-6:]]
            if self.rep is not None:
                msg["finds"] = [list(f) for f in self.rep.mine[-10:]]
            self.link.send(msg)
