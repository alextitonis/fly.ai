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
  handoff   an unconfirmed sighting (kind, where, how sure) goes out on the same broadcast. The nearest other drone that
            is on patrol and can afford the trip there and home (EnergyPolicy) claims it, flies there at its own layer
            height, looks, says whether it confirmed, and resumes its row. Separation stays as it is (height layers and
            holds). Pad keep-out applies on the detour, and on the patrol row while a pad is in `avoid`: the link is quiet,
            or that drone may be climbing or landing through this layer. The stored row is not rewritten; the leg bends
            around the pad, and a point sitting on the pad is skipped so the drone does not hover on the rim. With the
            link up and every teammate parked or on its own layer, `avoid` is empty and the row is unchanged. One drone
            holds a sighting. The hold lapses SIGHT_CLAIM_S after the claimer goes home or the link goes quiet, and
            DETOUR_S after the claim if the drone is still outside reach (the goal was clipped at the fence, or holds
            kept it short). It does not take
            that sighting again. TeamAgent(..., handoff=False) — the default — leaves the broadcast and the rows as they
            were. TeamAgent(..., row_keep=True) also bends rows around those pads and is only for measuring that cost.
  launches  a fleet takes off staggered by (flight + charge) / n so someone is usually out.
Each drone has its own pad on a dock station (pads PAD_GAP m apart). One pad shared in turns would keep three drones
waiting on one charger, so it was dropped.

The simulator side (SimBus, SimLink) and the fleet runner are in run_team.py's terms: one copy of the same seeded world
per drone, stepped in lockstep, so trees and the people and animals' moves are identical in every copy.
"""
from __future__ import annotations

import numpy as np

from .core import Command, Link, Vehicle
from .energy import EnergyPolicy
from .patrol import Route
from .report import Reporter

CLAIM_S = 8.0       # s: a teammate's row claim lapses this long after it was last heard
SIGHT_CLAIM_S = CLAIM_S   # s: a sighting claim lapses this long after it was last heard, and this long after the link goes quiet
SIGHT_TTL = 30.0    # s: an unconfirmed sighting is offered only while it is still fresh
LOOK_S = 6.0        # s: hover over a claimed sighting this long, unless it is confirmed sooner
DETOUR_S = 60.0     # s: release a held claim this long after taking it if still outside reach.
                    # a crossing of the patrol area at cruise is shorter, so a normal trip arrives;
                    # a goal clipped at the fence, or a string of holds, does not. This drone will not take it again.
APART = 3.0         # m across: closer than this, at a similar height, one of the two holds
LAYER_GAP = 1.2     # m up or down that counts as a similar height
PAD_GAP = 2.0       # m between pads on the dock station
PAD_KEEP = 2.0      # m across: stay this far from another drone's pad while it may be climbing or landing through us
LAYER = 1.5         # m between drones' patrol heights
CLEAR_STATION = 4.0 # m: the sim keeps trees at least this far off the station's first pad (run_team.py)


def _is_number(v) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool) and bool(np.isfinite(v))


def _is_pair(v) -> bool:
    return isinstance(v, (list, tuple, np.ndarray)) and len(v) == 2 and all(_is_number(c) for c in v)


def _valid_broadcast(msg) -> bool:
    """A teammate broadcast with the fields tick() and its readers rely on, in the shapes they rely on.

    The link is a LAN multicast (udp_link.py): anyone on it can send a dict, and a malformed one must be
    dropped, not crash the mission loop with a KeyError on msg["id"] or a TypeError on its xy/z/row.
    Optional fields are checked only when present, so older senders without them still count."""
    if not isinstance(msg, dict):
        return False
    if not isinstance(msg.get("id"), (int, np.integer)) or isinstance(msg.get("id"), bool):
        return False
    if not _is_pair(msg.get("xy")) or not _is_number(msg.get("z")) or not isinstance(msg.get("state"), str):
        return False
    if "t" in msg and not _is_number(msg["t"]):
        return False
    if msg.get("battery") is not None and not _is_number(msg["battery"]):
        return False
    if msg.get("home") is not None and not _is_pair(msg["home"]):
        return False
    if "sigma" in msg and not _is_number(msg["sigma"]):
        return False
    row = msg.get("row")
    if row is not None and (not isinstance(row, (int, np.integer)) or isinstance(row, bool)):
        return False
    done = msg.get("done", [])
    if not isinstance(done, (list, tuple)) or any(
            not isinstance(d, (list, tuple)) or len(d) != 2
            or not isinstance(d[0], (int, np.integer)) or isinstance(d[0], bool) or not _is_number(d[1]) for d in done):
        return False
    finds = msg.get("finds", [])
    if not isinstance(finds, (list, tuple)) or any(
            not isinstance(f, (list, tuple)) or len(f) < 3 or not isinstance(f[0], str)
            or not _is_number(f[1]) or not _is_number(f[2]) for f in finds):
        return False
    sights = msg.get("sights") or []
    if not isinstance(sights, (list, tuple)) or any(
            not isinstance(s, (list, tuple)) or len(s) < 5 or not _is_number(s[1]) or not _is_number(s[2])
            or not _is_number(s[3]) for s in sights):
        return False
    looked = msg.get("looked") or []
    return isinstance(looked, (list, tuple)) and all(isinstance(x, (list, tuple)) and len(x) >= 2 for x in looked)


def affords_detour(energy: EnergyPolicy, level: float | None, here: np.ndarray, sight: np.ndarray, home: np.ndarray,
                   height: float, sigma: float = 0.0) -> bool:
    """Battery covers flying to the sighting and home from there. `EnergyPolicy` sees that whole path as the way home."""
    if level is None:
        return False
    via = float(np.hypot(*(np.asarray(sight, float) - here)) + np.hypot(*(np.asarray(home, float) - sight)))
    return not energy.must_return(float(level), via, height, sigma)


def _near_pad(xy: np.ndarray, pads) -> bool:
    """True if `xy` is inside the keep-out of any pad in `pads`."""
    return any(float(np.hypot(*(np.asarray(xy, float) - np.asarray(p, float)))) < PAD_KEEP for p in pads)


def _seg_dist(a: np.ndarray, b: np.ndarray, p: np.ndarray) -> float:
    """Distance from point `p` to the segment `a` -> `b`."""
    d = b - a
    L2 = float(np.dot(d, d))
    if L2 < 1e-12:
        return float(np.hypot(*(a - p)))
    t = float(np.clip(np.dot(p - a, d) / L2, 0.0, 1.0))
    return float(np.hypot(*(a + t * d - p)))


def _around(here: np.ndarray, goal: np.ndarray, pad: np.ndarray, radius: float) -> np.ndarray | None:
    """A waypoint that keeps the straight legs clear of the circle around `pad`, or None if `here` -> `goal` already is.

    The mission flies the straight line to whatever goal it is given, so a row that merely ends outside the circle can
    still cut through a pad. Go out to the side that stays clear; if the goal itself is inside the circle, stop at the
    rim instead of flying in.
    """
    if _seg_dist(here, goal, pad) >= radius - 1e-2:
        return None
    if float(np.hypot(*(here - pad))) < radius:
        v = here - pad
        d = float(np.hypot(*v))
        return pad + (np.array([radius, 0.0]) if d < 1e-6 else v / d * radius)
    if float(np.hypot(*(goal - pad))) < radius:
        d = goal - here
        w = here - pad
        A, B, C = float(np.dot(d, d)), 2 * float(np.dot(w, d)), float(np.dot(w, w)) - radius * radius
        disc = B * B - 4 * A * C
        if A < 1e-12 or disc < 0:
            return None
        t = (-B - np.sqrt(disc)) / (2 * A)          # first hit, travelling here -> goal
        return here + float(np.clip(t, 0.0, 1.0)) * d
    direction = goal - here
    n = np.array([-direction[1], direction[0]], float)
    L = float(np.hypot(*n))
    n = np.array([0.0, 1.0]) if L < 1e-9 else n / L
    for scale in (1.0, 1.5, 2.0):
        cands = [pad + n * radius * scale, pad - n * radius * scale]
        clear = [s for s in cands
                 if _seg_dist(here, s, pad) >= radius - 1e-2 and _seg_dist(s, goal, pad) >= radius - 1e-2]
        if clear:
            clear.sort(key=lambda s: float(np.hypot(*(s - here)) + np.hypot(*(goal - s))))
            return clear[0]
    # No point on the perpendicular through the pad keeps both legs clear (the
    # old fallback returned pad + n * 2 * radius unchecked, and a leg to it
    # could still cut the circle). Intersect a tangent line from `here` with
    # one from `goal` instead: each leg then lies on a line tangent to the
    # circle, so neither leg comes closer than `radius`. A tangent line is
    # {x: u . (x - pad) = radius} for a unit u with u . (endpoint - pad) =
    # radius; each endpoint outside the circle gives two such u.
    def tangent_normals(endpoint: np.ndarray) -> list[np.ndarray]:
        v = endpoint - pad
        d = float(np.hypot(*v))
        a = radius / d
        b = np.sqrt(max(0.0, 1.0 - a * a))
        unit = v / d
        perp = np.array([-unit[1], unit[0]])
        return [a * unit + b * perp, a * unit - b * perp]

    candidates = []
    for u in tangent_normals(here):
        for v in tangent_normals(goal):
            try:
                w = pad + np.linalg.solve(np.stack([u, v]), np.array([radius, radius]))
            except np.linalg.LinAlgError:
                continue
            candidates.append(w)
    # Antipodal endpoints on the rim have parallel tangent lines, so no
    # tangent intersection exists; near-parallel normals can also intersect
    # arbitrarily far away. Farther points on the perpendicular through the
    # pad are the bounded alternative: both legs approach the radius from
    # below as the point recedes, so a large enough scale clears the same
    # radius - 1e-2 bar, and the shortest clear candidate wins either way.
    for scale in (3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0):
        candidates += [pad + n * radius * scale, pad - n * radius * scale]
    clear = [w for w in candidates
             if _seg_dist(here, w, pad) >= radius - 1e-2 and _seg_dist(w, goal, pad) >= radius - 1e-2]
    if clear:
        return min(clear, key=lambda w: float(np.hypot(*(w - here)) + np.hypot(*(goal - w))))
    return pad + n * radius * 2.0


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
        lo, hi = min(y0, y1), max(y0, y1)
        self.rows = list(np.arange(lo + swath / 2, hi, swath))
        if self.rows and self.rows[-1] + swath / 2 < hi - 1e-9:   # the far-edge strip no row reaches, as in Lawnmower (#380)
            n = len(self.rows)
            if n > 1 and (hi - lo - swath) / (n - 1) <= 1.125 * swath:
                self.rows = list(np.linspace(lo + swath / 2, hi - swath / 2, n))   # a sliver: spread the rows (#389)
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
        self.detour: np.ndarray | None = None          # station frame: fly here before the next row point
        self.avoid: list[np.ndarray] = []              # pads (station frame) a leg must stay PAD_KEEP m clear of
        self.row_keep = False                          # measurement only: also keep rows off those pads
        self.row_avoid = False                         # hand-off: while `avoid` is set, a row leg stays clear of those pads too
        self.here: np.ndarray | None = None            # last position advance() saw, station frame

    def set_detour(self, xy: np.ndarray | None) -> None:
        """A point to fly to (station frame) before the row carries on, or None to resume the row.
        The mission pulls this goal inside the fence the same way it pulls a row waypoint."""
        self.detour = None if xy is None else np.asarray(xy, float).copy()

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
        pts = [np.array([x, y]) for x in xs]
        if self.row_keep and self.avoid:                 # measurement only: a point on someone else's pad is dropped
            kept = [p for p in pts if not self._on_pad(p)]
            if kept:
                pts = kept
        self.row, self.points, self.i = best, pts, 0

    def _on_pad(self, pt: np.ndarray) -> bool:
        return _near_pad(pt, self.avoid)

    def _clear(self, raw: np.ndarray) -> np.ndarray:
        """Bend `raw` so the straight line from where we are stays PAD_KEEP m off every avoided pad."""
        if not self.avoid or self.here is None:
            return raw
        g = np.asarray(raw, float).copy()
        for _ in range(len(self.avoid) + 1):
            moved = False
            for pad in self.avoid:
                w = _around(self.here, g, np.asarray(pad, float), PAD_KEEP)
                if w is not None:
                    g = w
                    moved = True
                    break
            if not moved:
                break
        return g

    def _row_clears(self) -> bool:
        """Bend this row leg around `avoid`. Measurement keep-out always does. Hand-off does while a pad may be occupied."""
        return self.row_keep or (self.row_avoid and bool(self.avoid))

    def goal(self) -> np.ndarray | None:
        if self.detour is not None:
            raw = self._clear(self.detour)               # the detour leg always keeps off avoided pads
        elif self.row is None:
            raw = None if not self.rows else np.array([self.x0, self.rows[0]])
        else:
            raw = self._clear(self.points[self.i]) if self._row_clears() else self.points[self.i]
        if raw is None:
            return None
        return self.offset_goal(raw)

    def _skip_pads(self, here: np.ndarray) -> None:
        """Drop a row point that sits on a pad once avoid appears, including one already chosen.

        goal() would otherwise bend that point out to the rim. The rim is farther than reach from the point, so
        advance() never steps past it and the drone hovers there. Skipping is what _pick does for a new row.
        """
        guard = 0
        while self.row is not None and self.points and self.i < len(self.points) and self._on_pad(self.points[self.i]):
            self.i += 1
            if self.i >= len(self.points):
                self.last_done[self.row] = self.now
                self.just_done.append((self.row, self.now))
                self.done_rows += 1
                self._pick(here)
            guard += 1
            if guard > len(self.rows) + 2:
                break

    def offset_goal(self, g: np.ndarray) -> np.ndarray:
        return g - self.offset

    def advance(self, here: np.ndarray, reach: float) -> None:
        here = np.asarray(here, float) + self.offset
        self.here = here
        if self.detour is not None:                          # the row waits; the claimer resumes it where it left off
            return
        if self.row is None:
            self._pick(here)
            if self._row_clears():
                self._skip_pads(here)
            return
        if self._row_clears():
            self._skip_pads(here)
            if self.row is None or self.i >= len(self.points):
                return
        if np.hypot(*(self.points[self.i] - here)) < reach:
            self.i += 1
            if self.i >= len(self.points):
                self.last_done[self.row] = self.now
                self.just_done.append((self.row, self.now))
                self.done_rows += 1
                self._pick(here)
                if self._row_clears():
                    self._skip_pads(here)

    def leave(self) -> None:
        """Going home: stop claiming the row (it stays half done; whoever takes it flies it whole)."""
        self.row, self.points, self.i = None, [], 0
        self.detour = None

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


class SightingHandoff:
    """One drone's half of a hand-off. Sightings and claims ride on the team's ordinary broadcast; nothing here sends on its own.

    A sighting id is "<drone>:<find id>". The drone that first saw it does not claim it (it already looked). Of the others
    on patrol who can afford the detour, the nearest claims it, and a tie goes to the lower id. A second claim on the same
    sighting loses to whichever of the two is nearer. The claim lapses SIGHT_CLAIM_S after it stops being heard, which is
    what happens when the claimer goes home or the link drops. While the link has been quiet that long, nobody takes a new one.
    """

    def __init__(self, me: int):
        self.me = me
        self.open: dict[str, dict] = {}                    # sid -> sight (xy in the station frame)
        self.claims: dict[str, dict[int, float]] = {}      # sid -> drone -> when we last heard them claim it
        self.closed: set[str] = set()
        self.holding: str | None = None
        self.job: dict | None = None
        self.look_from: float | None = None
        self.looking = False
        self.detour: np.ndarray | None = None
        self.looked: list[list] = []                       # [sid, 1 confirmed / 0 not], kept for the lossy link
        self.last_rx: float | None = None
        self.msg_t: dict[int, float] = {}                  # newest sender-timestamp applied per drone
        self.took = self.confirmed_n = self.denied_n = 0
        self.held_from: float | None = None            # sim time the current claim was taken
        self.passed: set[str] = set()                  # sightings this drone gave up on after DETOUR_S: not taken again
        self.claim_spans: list[tuple[float, float]] = []   # (taken at, released at) for claims that have ended

    def hear(self, msg: dict, t: float) -> None:
        self.last_rx = t
        src = int(msg["id"])
        sent_t = float(msg["t"]) if "t" in msg else t
        if sent_t + 1e-9 < self.msg_t.get(src, -1.0):
            return                                         # an older packet than one already applied
        self.msg_t[src] = sent_t
        for sid in list(self.claims):                     # this packet is the truth about what `src` claims
            self.claims[sid].pop(src, None)
            if not self.claims[sid]:
                del self.claims[sid]
        claim = msg.get("claim")
        if claim:
            self.claims.setdefault(str(claim), {})[src] = t
        for item in msg.get("sights") or []:
            if not isinstance(item, (list, tuple)) or len(item) < 5:
                continue
            sid = str(item[4])
            if sid in self.closed:
                continue
            try:
                origin = int(sid.split(":", 1)[0])
            except ValueError:
                continue
            self.open[sid] = {"sid": sid, "kind": item[0], "xy": np.array([float(item[1]), float(item[2])]),
                              "sure": float(item[3]), "src": origin, "heard": t}
        for item in msg.get("looked") or []:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            sid = str(item[0])
            self.closed.add(sid)
            self.open.pop(sid, None)
            self.claims.pop(sid, None)
            if self.holding == sid:
                self._release(t)

    def _live(self, heard_t: float, now: float) -> bool:
        return now - heard_t < SIGHT_CLAIM_S

    def _link_fresh(self, t: float) -> bool:
        return self.last_rx is not None and self._live(self.last_rx, t)

    def _close_span(self, t: float | None) -> None:
        if self.held_from is not None and t is not None:
            self.claim_spans.append((float(self.held_from), float(t)))
        self.held_from = None

    def _release(self, t: float | None = None) -> None:
        """Drop the claim without a verdict, so someone else may take it once it lapses."""
        self._close_span(t)
        if self.holding is not None:
            self.claims.get(self.holding, {}).pop(self.me, None)
        self.holding = self.job = self.detour = self.look_from = None
        self.looking = False

    def _finish(self, confirmed: bool, t: float | None = None) -> None:
        self._close_span(t)
        if self.holding is not None:
            self.closed.add(self.holding)
            self.looked.append([self.holding, 1 if confirmed else 0])
            del self.looked[:-6]
            self.open.pop(self.holding, None)
            self.claims.pop(self.holding, None)
            if confirmed:
                self.confirmed_n += 1
            else:
                self.denied_n += 1
        self.holding = self.job = self.detour = self.look_from = None
        self.looking = False

    def _expire(self, t: float) -> None:
        # an offer lasts SIGHT_TTL; a claim lasts the shorter SIGHT_CLAIM_S
        self.open = {k: s for k, s in self.open.items() if t - s["heard"] <= SIGHT_TTL}
        for sid in list(self.claims):
            book = {i: ht for i, ht in self.claims[sid].items() if self._live(ht, t)}
            if book:
                self.claims[sid] = book
            else:
                del self.claims[sid]

    def _holder(self, sid: str, sight: dict, me: dict, peers: dict, t: float) -> int | None:
        book = self.claims.get(sid, {})
        fresh = [i for i, ht in book.items() if self._live(ht, t)]
        if not fresh:
            return None

        def key(i: int) -> tuple[float, int]:
            if i == self.me:
                xy = me["xy"]
            else:
                p = peers.get(i)
                xy = None if p is None else np.asarray(p["xy"], float)
            dist = 1e18 if xy is None else float(np.hypot(*(xy - sight["xy"])))
            return (dist, i)

        return min(fresh, key=key)

    def _winner(self, sight: dict, me: dict, peers: dict, t: float, energy: EnergyPolicy) -> int | None:
        """Nearest other drone on patrol that can afford the detour. Lower id breaks a tie. None if nobody can."""
        cands: list[tuple[float, int]] = []

        def add(i: int, info: dict, heard_ok: bool) -> None:
            if not heard_ok or i == sight["src"] or info.get("state") != "PATROL":
                return
            battery, home = info.get("battery"), info.get("home")
            if battery is None or home is None:
                return
            xy = np.asarray(info["xy"], float)
            if not affords_detour(energy, battery, xy, sight["xy"], np.asarray(home, float), float(info.get("z", 0.0)),
                                  float(info.get("sigma", 0.0))):
                return
            cands.append((float(np.hypot(*(xy - sight["xy"]))), i))

        add(self.me, me, True)
        for pid, peer in peers.items():
            add(int(pid), peer, self._live(peer["heard"], t))
        if not cands:
            return None
        cands.sort()
        return cands[0][1]

    def step(self, t: float, me: dict, peers: dict, energy: EnergyPolicy, reach: float, confirmed, avoid=()) -> None:
        """Update `detour` (station frame, or None) and `looking`. `confirmed(kind, xy) -> bool` is the caller's reporter.
        `avoid` is pads the detour must not enter: the drone there may be climbing or landing through this layer."""
        self._expire(t)
        if me["state"] != "PATROL":
            self._release(t)                       # going home (or not out): the claim stops here, and lapses for the others
            return
        if self.holding is not None and not self._link_fresh(t):
            self._release(t)                       # link quiet for SIGHT_CLAIM_S: the claim has timed out
            return
        if self.holding is not None:
            if self.job is None or self.holding in self.closed:
                self._release(t)
                return
            if _near_pad(self.job["xy"], avoid):
                self._release(t)                   # the sighting is on a pad we have to stay clear of
                return
            self.claims.setdefault(self.holding, {})[self.me] = t
            holder = self._holder(self.holding, self.job, me, peers, t)
            winner = self._winner(self.job, me, peers, t, energy)
            if (holder is not None and holder != self.me) or winner != self.me:
                self._release(t)                   # the nearer claimer keeps it; this drone does not
                return
            kind, xy = self.job["kind"], self.job["xy"]
            if confirmed(kind, xy):
                self._finish(True, t)
                return
            dist = float(np.hypot(*(me["xy"] - xy)))
            if dist <= reach:
                if self.look_from is None:
                    self.look_from = t
                self.looking = True
                if t - self.look_from >= LOOK_S:
                    self._finish(False, t)
                    return
            else:
                # fence-clipped goal, or held short of the point: stop spending the flight on it
                if self.held_from is not None and t - self.held_from >= DETOUR_S:
                    self.passed.add(self.holding)
                    self._release(t)
                    return
                self.look_from = None
                self.looking = False
            self.detour = np.asarray(xy, float)
            return
        self.looking = False
        self.detour = None
        if not self._link_fresh(t):
            return
        best: tuple[float, str, dict] | None = None
        for sid, sight in self.open.items():
            if sight["src"] == self.me or sid in self.closed or sid in self.passed or _near_pad(sight["xy"], avoid):
                continue
            holder = self._holder(sid, sight, me, peers, t)
            if holder is not None and holder != self.me:
                continue                               # someone already holds it
            winner = self._winner(sight, me, peers, t, energy)
            if winner != self.me:                      # single claimer: only the nearest drone that can afford it
                continue
            dist = float(np.hypot(*(me["xy"] - sight["xy"])))
            if best is None or dist < best[0] or (dist == best[0] and sid < best[1]):
                best = (dist, sid, sight)
        if best is None:
            return
        _, sid, sight = best
        self.holding = sid
        self.job = {"sid": sid, "kind": sight["kind"], "xy": np.array(sight["xy"], float), "src": sight["src"]}
        self.claims.setdefault(sid, {})[self.me] = t
        self.detour = np.array(self.job["xy"], float)
        self.look_from = None
        self.held_from = t
        self.took += 1


def own_sights(me: int, reporter: TeamReporter | None, offset: np.ndarray, t: float, closed: set[str]) -> list[list]:
    """Unconfirmed sightings this drone still has, station frame: [kind, x, y, sure, sid]."""
    if reporter is None:
        return []
    rows = []
    for f in reporter.r.finds:
        if f["sightings"] >= reporter.r.confirm or t - float(f["last_t"]) > SIGHT_TTL:
            continue
        sid = f"{me}:{f['id']}"
        if sid in closed:
            continue
        rows.append((float(f["last_t"]), [f["kind"], round(float(f["x"] + offset[0]), 2), round(float(f["y"] + offset[1]), 2),
                                          round(float(f["confidence"]), 3), sid]))
    rows.sort(key=lambda r: -r[0])
    return [r[1] for r in rows[:8]]


def sight_confirmed(reporter: TeamReporter | None, offset: np.ndarray, kind: str, xy: np.ndarray) -> bool:
    """True if this drone, or a teammate, has already confirmed that kind within the merge radius."""
    if reporter is None:
        return False
    m = reporter.r.merge.get(kind, 4.0)
    for f in reporter.r.finds:
        if f["kind"] == kind and f["sightings"] >= reporter.r.confirm and np.hypot(f["x"] + offset[0] - xy[0], f["y"] + offset[1] - xy[1]) < m:
            return True
    return any(k == kind and np.hypot(x - xy[0], y - xy[1]) < m for k, x, y in reporter.known)


class TeamAgent:
    """One drone's teamwork, run each tick beside its Mission: read the link, update the row ledger and known finds,
    decide whether to hold, and say its own news twice a second."""

    def __init__(self, me: int, mission, link: Link | None, route: TeamRoute | None, vehicle: TeamVehicle, offset: np.ndarray,
                 reporter: TeamReporter | None, every: float = 0.5, handoff: bool = False, pads=None, row_keep: bool = False):
        self.me, self.m, self.link, self.route, self.v = me, mission, link, route, vehicle
        self.offset, self.rep, self.every = np.asarray(offset, float), reporter, every
        self.row_keep = bool(row_keep)
        self.pads = [] if pads is None else [np.asarray(p, float) for p in pads]
        if self.route is not None:
            self.route.row_keep = self.row_keep
            # a row over a pad meets a drone landing through this layer. The detour already bends; the row must too
            # while that pad is in `avoid` (link quiet, or the drone there is not known to be on its own layer).
            self.route.row_avoid = bool(handoff)
        self.next = 0.0
        self.peers: dict[int, dict] = {}                    # id -> last message, with "heard" time
        self.sent_finds = 0
        self._separating = False
        self.hf = SightingHandoff(me) if handoff and link is not None else None

    def _pads_to_clear(self, t: float, z: float) -> list:
        """Pads whose drone may be passing through our height. A fresh report of them parked, or out on their own layer,
        means the pad is empty at this height and the row can cross it as before."""
        out = []
        for i, pad in enumerate(self.pads):
            if i == self.me:
                continue
            q = self.peers.get(i)
            if q is not None and t - float(q["heard"]) < 2.0:
                state = q.get("state")
                dz = abs(z - float(q.get("z", z)))
                if state == "CHARGE" or (state in ("PATROL", "RETURN") and dz >= 1.0):
                    continue
            out.append(pad)
        return out

    def tick(self) -> None:
        t = self.v.t
        if self.route is not None:
            self.route.now = t
        if self.link is not None:
            for msg in self.link.receive():
                if not _valid_broadcast(msg):
                    continue            # a malformed broadcast is dropped, not a crash mid-flight
                self.peers[int(msg["id"])] = {**msg, "heard": t}
                if self.route is not None:
                    self.route.heard(msg, t)
                if self.rep is not None:
                    for f in msg.get("finds", []):
                        f = tuple(f)
                        if f not in self.rep.known:      # teammates re-carry their last 10 finds twice a second:
                            self.rep.known.append(f)     # a find already told is recorded once, not once per broadcast
                if self.hf is not None:
                    self.hf.hear(msg, t)
        p = self.m.pose
        me_xy = p.xy + self.offset
        hold = False
        if self.m.state in ("PATROL", "RETURN"):
            for pid, q in self.peers.items():
                if pid < self.me and t - q["heard"] < 2.0 and q["state"] in ("PATROL", "RETURN", "TAKEOFF", "LAND"):
                    if np.hypot(*(me_xy - np.array(q["xy"]))) < APART and abs(p.z - q["z"]) < LAYER_GAP:
                        hold = True
        if hold and not self._separating:
            self.v.holds += 1
        self._separating = hold
        looking = False
        avoid: list = []
        if self.route is not None and (self.hf is not None or self.row_keep):
            avoid = self._pads_to_clear(t, p.z)
            self.route.avoid = avoid
        elif self.route is not None:
            self.route.avoid = []
        if self.hf is not None and self.route is not None:
            if self.m.state != "PATROL" and self.route.row is not None:
                self.route.leave()
            home_xy = self.offset + np.asarray(self.m.home, float)
            lvl = self.m.hw.battery.level()
            me = {"state": self.m.state, "xy": me_xy, "z": p.z, "battery": lvl, "home": home_xy, "sigma": p.sigma}
            self.hf.step(t, me, self.peers, self.m.energy, self.m.cfg.reach,
                         lambda kind, xy, rep=self.rep, off=self.offset: sight_confirmed(rep, off, kind, xy),
                         avoid)
            self.route.set_detour(self.hf.detour)
            looking = self.hf.looking
        elif self.route is not None and self.m.state != "PATROL" and self.route.row is not None:
            self.route.leave()
        self.v.hold = hold or looking
        if self.link is not None and t >= self.next:
            self.next = t + self.every
            lvl = self.m.hw.battery.level()
            msg = {"id": self.me, "t": round(t, 2), "xy": [round(float(me_xy[0]), 2), round(float(me_xy[1]), 2)], "z": round(p.z, 2),
                   "state": self.m.state, "battery": round(lvl, 3) if lvl is not None else None}
            if self.route is not None:
                msg["row"] = self.route.row if self.m.state == "PATROL" else None
                msg["done"] = [[r, round(w, 1)] for r, w in self.route.just_done[-6:]]
            if self.rep is not None:
                # plain floats, centimetres: a numpy scalar does not survive UdpLink's JSON envelope, and the
                # duplicate check only cares about metres
                msg["finds"] = [[f[0], round(float(f[1]), 2), round(float(f[2]), 2)] for f in self.rep.mine[-10:]]
            if self.hf is not None:
                home_xy = self.offset + np.asarray(self.m.home, float)
                msg["home"] = [round(float(home_xy[0]), 2), round(float(home_xy[1]), 2)]
                msg["sights"] = own_sights(self.me, self.rep, self.offset, t, self.hf.closed)
                msg["claim"] = self.hf.holding
                msg["looked"] = [list(x) for x in self.hf.looked[-6:]]
            self.link.send(msg)
