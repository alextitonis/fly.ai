"""A fleet in the simulator: n drones, each in its own copy of the same seeded world, stepped in lockstep (team.py).

    python -m autonomy.run_team --seed 9900 --mode team              # 3 drones that talk (rows, apart, finds)
    python -m autonomy.run_team --seed 9900 --mode alone             # the same 3, no link: each mows the whole area itself
    python -m autonomy.run_team --seed 9900 --mode team --down 300 600   # link dead from 300 s to 600 s
    python -m autonomy.run_team --seed 10001 --mode team --handoff      # hand an unconfirmed sighting to the nearest drone
    python -m autonomy.run_team handoff --from-seed 10001 --runs 8      # with/without hand-off, link up and down
    python -m autonomy.run_team handoff --from-seed 10001 --runs 8 --down 60 360   # link down from 60 s to 360 s
    python -m autonomy.run_team score --test 7

Both modes: own pad each on one station (team.PAD_GAP apart, trees kept team.station_clear() m off), own height layer, the same
staggered launches, GPS on, the stand-in pad finder and detector. A drone's sensors use seed + 7919 x its number (drone 0
= a solo run's). The trees are not a solo run's: the wider clearing moves some.

Measured from the truth, never seen by the drones:
  mean_age   s since each 1 m cell of the patrol area was last under a camera (any drone, patrolling above 3 m),
             averaged over cells and over time after the first WARM s. Lower = the area is watched more evenly.
  min_sep    closest two airborne drones came (3D, m); close = moments under TOO_CLOSE m.

Dev 12-02/03 (seeds 9900, 9901, runs/autonomy/team/dev/): mean age team 39.1 / 42.3 s, alone 48.1 / 41.3 s (pooled 0.91 x);
no failures; every drone charged 2-3 times; all 7 targets both ways; closest: team 1.67 / 2.11 m, alone 1.56 / 0.77 m.

Test 7, rules fixed 12-03 before any test seed ran: seeds 9991-9998, 15 min, 3 drones, each seed three ways: team, alone,
and team with the link down from 300 to 600 s (down). Into runs/autonomy/team/test7/.
    SAFE     no failure (crash, flat battery, leaving the fence, emergency landing) in any team or down run, and no two
             airborne drones closer than 1.0 m in them
    CYCLE    every drone of every team run docks and charges at least twice
    COVERS   team mean cell age summed over the 8 seeds at most 0.95 x the alone fleet's
    DROP     the down runs: mean age summed at most 1.00 x the alone fleet's (SAFE covers their safety)
    FINDS    team finds at least 90% of all targets, pooled
Reported, no rule: per-seed age ratios, closest approach alone, repeat reports, holds, link messages lost.

Hand-off (`--handoff`, dev seeds 10001 and up only): the same team, plus a second look at an unconfirmed sighting by the
nearest drone that can afford it (team.py). `handoff` prints confirmed finds, false finds, seconds from the first sighting
of a real target to a confirmation, area watched (mean cell age, s), closest approach and failures, and whether a claim
or a look actually happened: claims, looks_confirmed, looks_denied, claimer_confirms (targets whose first confirmation
came from the drone holding that claim), claims_in_down (claims active during the link-down window) and confirms_in_down.
`keep` is the same runs with pad keep-out on the rows all the time and no claims, so that cost can be told from the detours.
Hand-off itself keeps a row clear of a pad only while that pad is in `avoid` (the link is quiet, or that drone may be
crossing this layer). Link up and link down (default `--down 300 600` on a 15 min run; pass `--down` to move the window).
Seeds 9900-9998 stay the finished tests.

RESULT test 7 (12-03): PASSED 5 of 5. SAFE: 24 runs, no failures; closest team 1.39 m, down 1.51 m (alone 0.76 m).
CYCLE: every team drone charged 2-3 times. COVERS: age 0.912 x alone. DROP: 0.959 x. FINDS: 100%.
Per seed (team / alone / down, s): 9991 41.9/47.6/45.8, 9992 42.6/48.9/48.0, 9993 43.9/41.3/47.3 (alone won),
9994 42.8/48.0/45.5, 9995 43.6/49.8/44.4, 9996 40.3/40.5/41.6, 9997 43.9/49.9/42.9, 9998 43.9/49.9/45.2.
Repeat reports team 162, alone 372, down 177; holds 7 over 8 runs; link lost 19.6% (incl. the down window).
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import queue
import sys
import time

os.environ.setdefault("NUMBA_NUM_THREADS", "2")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from . import sim_backend  # noqa: E402
from .core import Hardware  # noqa: E402
from .energy import EnergyPolicy  # noqa: E402
from .localize import FusedLocalizer  # noqa: E402
from .mission import Mission, MissionConfig  # noqa: E402
from .patrol import Lawnmower  # noqa: E402
from .run_sim import MATCH, ScoredReporter  # noqa: E402
from .sim_backend import (HERE, PatrolWorld, SimBattery, SimBeacon, SimDock, SimDownCamera, SimGps, SimMotion, SimPadFinder,  # noqa: E402
                          SimTruthDetector, SimVehicle, _footprint)
from .steer import PlainSteer  # noqa: E402
from .team import LAYER, SimBus, SimLink, TeamAgent, TeamReporter, TeamRoute, TeamVehicle, pad_offsets, station_clear  # noqa: E402
from .udp_link import DEFAULT_GROUP, UdpLink, pick_free_udp_port  # noqa: E402


class _SingleValueAction(argparse.Action):
    """Store a scalar option, rejecting a repeated occurrence.

    Plain ``argparse`` silently keeps the last value when a scalar
    option is given twice, so a duplicated flag (for example from a
    copied command line) would quietly discard the first value
    instead of failing closed like the rest of this CLI.
    """

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        seen = getattr(namespace, "_single_value_options_seen", None)
        if seen is None:
            seen = set()
            namespace._single_value_options_seen = seen
        if self.dest in seen:
            parser.error(f"argument {option_string}: may only be given once")
        seen.add(self.dest)
        setattr(namespace, self.dest, values)


OUT = HERE / "runs" / "autonomy" / "team"
WARM = 120.0
TOO_CLOSE = 1.0


def build(i: int, a, offsets, bus: SimBus | None, link_override=None):
    forest = sim_backend.forest
    forest.CLEAR = station_clear(offsets)     # every pad at least PAD_GAP inside the clearing
    world = PatrolWorld(a.seed, film=(i == 0 and getattr(a, "film", False)))     # film_team.py: only drone 0's world is drawn
    world.home = forest.START + offsets[i]
    v = SimVehicle(world)
    tv = TeamVehicle(v)
    s = a.seed + 7919 * i
    cam = SimDownCamera(v)
    if link_override is not None:
        link = link_override(v) if callable(link_override) else link_override
    elif bus is not None:
        link = SimLink(bus, i, lambda: v.t, lambda: world.pos[:2] - forest.START)
    else:
        link = None
    hw = Hardware(vehicle=tv, motion=SimMotion(v, s), battery=SimBattery(v, a.flight_time, a.charge_time), dock=SimDock(v),
                  gps=SimGps(v, s), down_camera=cam, beacon=SimBeacon(world, v, s), link=link)
    o = offsets[i]
    f = a.fence
    stagger = (a.flight_time + a.charge_time) / a.drones
    cfg = MissionConfig(height=a.height + LAYER * i, fence=(-f - o[0], -f - o[1], a.size + f - o[0], a.size + f - o[1]), first_takeoff=i * stagger)
    swath = 2 * _footprint(np.array([0, 0, a.height]), cam) * 0.8
    if a.mode == "team":
        route = TeamRoute(i, 0.0, 0.0, a.size, a.size, swath, o, cruise=a.speed)
    else:
        route = Lawnmower(-o[0], -o[1], a.size - o[0], a.size - o[1], swath)
    rep = ScoredReporter(OUT / f"{a.name}_d{i}.jsonl", world)
    trep = TeamReporter(rep, o) if a.mode == "team" else None
    m = Mission(hw, FusedLocalizer(), route, PlainSteer(speed=a.speed), EnergyPolicy(flight_time=a.flight_time, cruise=a.speed),
                [SimTruthDetector(world, v, cam, s)], SimPadFinder(world, cam, s), rep, cfg)
    agent = TeamAgent(i, m, link, route if a.mode == "team" else None, tv, o, trep,
                      handoff=bool(getattr(a, "handoff", False)) and a.mode == "team", pads=offsets,
                      row_keep=bool(getattr(a, "row_keep", False)) and a.mode == "team")
    return {"world": world, "v": v, "tv": tv, "hw": hw, "m": m, "rep": rep, "trep": trep, "agent": agent, "cfg": cfg, "route": route}


def fleet_name(a) -> str:
    tag = a.mode
    if getattr(a, "link", "sim") == "udp":
        tag += "_udp"
    if getattr(a, "handoff", False):
        tag += "_handoff"
    if getattr(a, "row_keep", False):
        tag += "_keep"
    if getattr(a, "down", None):
        tag += "_down"
    return f"{tag}{a.drones}_{a.seed}"


def _note_confirms(fleet, seen: set, target_first: dict, target_conf: dict, claimer_conf: dict) -> None:
    """First sighting and confirmation of each real target, from the reporters. The drones never see the match.

    `claimer_conf[target]` is True when the earliest confirmation of that target came from a drone that was holding
    a claim on it at that moment.
    """
    for di, d in enumerate(fleet):
        rep, home = d["rep"], d["world"].home
        for f in rep.finds:
            pos = np.array([f["x"], f["y"]], float)
            best_i, best_d = None, 1e9
            for ti, tg in enumerate(d["world"].targets):
                if tg["kind"] != f["kind"]:
                    continue
                dist = float(np.hypot(*(tg["pos"] - home - pos)))
                if dist < MATCH[tg["kind"]] and dist < best_d:
                    best_i, best_d = ti, dist
            if best_i is None:
                continue
            target_first[best_i] = min(target_first.get(best_i, 1e18), float(f["first_t"]))
            if f["sightings"] >= rep.confirm and (di, f["id"]) not in seen:
                seen.add((di, f["id"]))
                tconf = float(f["last_t"])
                if tconf < target_conf.get(best_i, 1e18):
                    target_conf[best_i] = tconf
                    from_claimer = False
                    hf = d["agent"].hf
                    # Compare the claim to this find, not to the truth position: an animal may have moved.
                    if hf is not None and hf.holding is not None and hf.job is not None and hf.job.get("kind") == f["kind"]:
                        find_st = pos + d["agent"].offset
                        if float(np.hypot(*(np.asarray(hf.job["xy"], float) - find_st))) < MATCH[f["kind"]]:
                            from_claimer = True
                    claimer_conf[best_i] = from_claimer


def run(a, on_tick=None) -> dict:
    """on_tick(fleet, t, bus) after every tick (film_team.py's camera); returning True ends the run."""
    if not getattr(a, "name", None):
        a.name = fleet_name(a)
    offsets = pad_offsets(a.drones)
    bus = SimBus(a.seed, down=tuple(a.down) if a.down else None) if a.mode == "team" else None
    fleet = [build(i, a, offsets, bus) for i in range(a.drones)]
    start = sim_backend.forest.START
    n = int(a.size) + 1
    last_seen = np.zeros((n, n))
    gx, gy = np.meshgrid(np.arange(n) + 0.5, np.arange(n) + 0.5, indexing="ij")
    ages, age_t, cov_t = [], 0.0, 0.0
    min_sep, close, failed = 1e9, 0, []
    seen_conf: set = set()
    target_first: dict[int, float] = {}
    target_conf: dict[int, float] = {}
    claimer_conf: dict[int, bool] = {}
    wall0, next_print = time.time(), 60.0
    t = 0.0
    while t < a.minutes * 60:
        for d in fleet:
            d["agent"].tick()
            d["m"].tick()
        _note_confirms(fleet, seen_conf, target_first, target_conf, claimer_conf)
        t = fleet[0]["v"].t
        for i, d in enumerate(fleet):
            w, m, hw, cfg = d["world"], d["m"], d["hw"], d["cfg"]
            st = w.pos[:2] - start
            outside = not (-a.fence <= st[0] <= a.size + a.fence and -a.fence <= st[1] <= a.size + a.fence)
            if d["v"].crashed() or outside or hw.battery.charge <= 0 or m.state == "DOWN":
                failed.append({"drone": i, "t": round(t, 1), "why": "left fence" if outside else "crash" if d["v"].crashed() else
                               "battery empty" if hw.battery.charge <= 0 else "emergency landing"})
        if failed:
            break
        if on_tick is not None and on_tick(fleet, t, bus):
            break
        air = [(d["world"].pos - np.r_[start, 0.0]) for d in fleet if not d["v"].parked and d["world"].pos[2] > 0.5]
        for p in range(len(air)):
            for q in range(p + 1, len(air)):
                s = float(np.linalg.norm(air[p] - air[q]))
                min_sep = min(min_sep, s)
                close += s < TOO_CLOSE
        if t - cov_t >= 0.5:
            cov_t = t
            for d in fleet:
                if d["m"].state in ("PATROL", "RETURN") and d["world"].pos[2] > 3:
                    st = d["world"].pos[:2] - start
                    r = _footprint(np.array([0, 0, d["world"].pos[2]]), d["hw"].down_camera)
                    last_seen[np.hypot(gx - st[0], gy - st[1]) < r] = t
        if t - age_t >= 1.0 and t >= WARM:
            age_t = t
            ages.append(float((t - last_seen).mean()))
        if t >= next_print:
            next_print += 60
            states = "  ".join(f"{d['m'].state[:6]:6s} {f'{lvl:.2f}' if (lvl := d['hw'].battery.level()) is not None else '?'}"
                               for d in fleet)
            print(f"  t {t:5.0f} s  {states}  age {ages[-1] if ages else 0:5.1f} s  wall {time.time() - wall0:.0f} s", flush=True)

    first: dict[int, float] = {}
    reports = 0
    for d in fleet:
        for s in d["rep"].scored:
            reports += 1
            if s["target"] is not None:
                first[s["target"]] = 1.0
    targets = fleet[0]["world"].targets
    found = {k: [0, 0] for k in MATCH}
    for i, tg in enumerate(targets):
        found[tg["kind"]][1] += 1
        found[tg["kind"]][0] += i in first
    hits = sum(s["target"] is not None for d in fleet for s in d["rep"].scored)
    lags = [target_conf[i] - target_first[i] for i in target_conf if i in target_first and target_conf[i] >= target_first[i]]
    hf = [d["agent"].hf for d in fleet]
    spans: list[tuple[float, float]] = []
    for h in hf:
        if h is None:
            continue
        spans.extend(h.claim_spans)
        if h.held_from is not None:
            spans.append((float(h.held_from), float(t)))
    down_w = tuple(a.down) if a.down else None
    if down_w:
        d0, d1 = float(down_w[0]), float(down_w[1])
        claims_in_down = sum(1 for a0, a1 in spans if a0 < d1 and a1 > d0)
        claims_started_in_down = sum(1 for a0, _a1 in spans if d0 <= a0 < d1)
    else:
        claims_in_down = claims_started_in_down = 0
    confirm_ts = [float(v) for v in target_conf.values()]
    confirms_in_down = sum(1 for ct in confirm_ts if down_w and float(down_w[0]) <= ct < float(down_w[1]))
    # confirmations at or after the window opens: only these can differ between link up and link down
    confirms_from_down = sum(1 for ct in confirm_ts if down_w and ct >= float(down_w[0]))
    return {"seed": a.seed, "mode": a.mode, "link": "sim", "drones": a.drones,
            "handoff": bool(getattr(a, "handoff", False)), "row_keep": bool(getattr(a, "row_keep", False)), "down": a.down,
            "sim_s": round(t, 1), "wall_s": round(time.time() - wall0, 1),
            "failed": failed, "min_sep": round(min_sep, 2) if min_sep < 1e9 else None, "close": int(close),
            "charges": [d["m"].log.charges for d in fleet], "mean_age": round(float(np.mean(ages)), 2) if ages else None,
            "found": {k: f"{x[0]}/{x[1]}" for k, x in found.items()}, "found_n": sum(x[0] for x in found.values()), "targets": len(targets),
            "reports": reports, "repeat_reports": hits - len(first), "false": sum(s["target"] is None for d in fleet for s in d["rep"].scored),
            "suppressed": [d["trep"].dups if d["trep"] else 0 for d in fleet], "holds": [d["tv"].holds for d in fleet],
            "hold_s": [round(d["tv"].hold_s, 1) for d in fleet], "rows_done": [getattr(d["route"], "done_rows", None) for d in fleet],
            "laps": [getattr(d["route"], "laps", None) for d in fleet], "link_sent": bus.sent if bus else 0, "link_lost": bus.lost if bus else 0,
            "t_confirm_s": round(float(np.mean(lags)), 2) if lags else None, "t_confirm_n": len(lags),
            "claims": sum(h.took for h in hf if h is not None),
            "looks_confirmed": sum(h.confirmed_n for h in hf if h is not None),
            "looks_denied": sum(h.denied_n for h in hf if h is not None),
            "claimer_confirms": sum(1 for i in target_conf if claimer_conf.get(i)),
            "claims_in_down": claims_in_down, "claims_started_in_down": claims_started_in_down,
            "confirms_in_down": confirms_in_down, "confirms_from_down": confirms_from_down,
            "confirm_t_max": round(max(confirm_ts), 2) if confirm_ts else None,
            "events": [d["m"].log.events for d in fleet]}


def _worker_error(i: int, exc: BaseException) -> dict:
    """Result stub so run_udp never blocks on a worker that died before reporting."""
    return {
        "i": i, "error": f"{type(exc).__name__}: {exc}", "sim_s": 0.0,
        "failed": [{"drone": i, "t": 0.0, "why": f"worker error: {type(exc).__name__}"}],
        "charges": [], "scored": [], "targets": None, "suppressed": 0, "holds": 0, "hold_s": 0.0,
        "rows_done": None, "laps": None, "link_sent": 0, "link_lost": 0, "link_received": 0,
        "link_echo_dropped": 0, "link_age_dropped": 0, "link_oversize_dropped": 0,
        "claims": 0, "looks_confirmed": 0, "looks_denied": 0, "events": [],
        "t": np.empty(0, dtype=np.float64), "pos": np.empty((0, 3), dtype=np.float64),
        "air": np.empty(0, dtype=bool), "patrol": np.empty(0, dtype=bool),
    }


def _udp_worker(i: int, cfg_dict: dict, port: int, barrier, out_q) -> None:
    """Run one drone in its own process, talking to teammates over localhost UdpLink."""
    a = argparse.Namespace(**cfg_dict)
    offsets = pad_offsets(a.drones)
    link_holder: list[UdpLink] = []

    def make_link(v):
        if a.mode != "team":
            return None
        reach = float(a.udp_reach) if getattr(a, "udp_reach", 60.0) > 0.0 else None
        lk = UdpLink(
            group=a.udp_group,
            port=port,
            origin=f"drone-{i}",
            clock=lambda: v.t,
            loss=a.udp_loss,
            delay=a.udp_delay,
            reach=reach,
            where=lambda: v.w.pos[:2] - sim_backend.forest.START,
            down=tuple(a.down) if a.down else None,
            seed=a.seed + 53000 + i * 7919,
        )
        link_holder.append(lk)
        return lk

    limit_s = a.minutes * 60.0
    rate = float(a.rate)
    delay = float(a.udp_delay)
    # Keep barrier interval <= delay (or every tick when delay == 0) so every send happens before a
    # barrier at or prior to its due time (sent_at + delay).
    sync_every = min(0.5, delay) if delay > 0.0 else 0.0
    next_sync = sync_every
    t_log: list[float] = []
    pos_log: list[tuple[float, float, float]] = []
    air_log: list[bool] = []
    patrol_log: list[bool] = []
    failed = []
    result = None

    try:
        d = build(i, a, offsets, None, link_override=make_link)
        start = sim_backend.forest.START
        barrier.wait(timeout=30.0)
        wall0 = time.monotonic()
        while d["v"].t < limit_s:
            d["agent"].tick()
            d["m"].tick()
            t = d["v"].t
            w, m, hw = d["world"], d["m"], d["hw"]
            st = w.pos[:2] - start
            outside = not (-a.fence <= st[0] <= a.size + a.fence and -a.fence <= st[1] <= a.size + a.fence)
            if d["v"].crashed() or outside or hw.battery.charge <= 0 or m.state == "DOWN":
                failed.append({
                    "drone": i,
                    "t": round(t, 1),
                    "why": "left fence" if outside else "crash" if d["v"].crashed() else
                           "battery empty" if hw.battery.charge <= 0 else "emergency landing",
                })
                barrier.abort()
                break
            t_log.append(float(t))
            pos_log.append((float(st[0]), float(st[1]), float(w.pos[2])))
            air_log.append(not d["v"].parked and w.pos[2] > 0.5)
            patrol_log.append(m.state in ("PATROL", "RETURN") and w.pos[2] > 3.0)
            if rate > 0.0:
                target_wall = wall0 + t / rate
                rem = target_wall - time.monotonic()
                if rem > 0.001:
                    time.sleep(rem)
            elif t + 1e-9 >= next_sync:
                next_sync = t + sync_every if sync_every == 0.0 else next_sync + sync_every
                try:
                    barrier.wait(timeout=30.0)
                except Exception:
                    break

        lk = link_holder[0] if link_holder else None
        hf = d["agent"].hf
        result = {
            "i": i,
            "sim_s": round(d["v"].t, 1),
            "failed": failed,
            "charges": d["m"].log.charges,
            "scored": d["rep"].scored,
            "targets": d["world"].targets if i == 0 else None,
            "suppressed": d["trep"].dups if d["trep"] else 0,
            "holds": d["tv"].holds,
            "hold_s": round(d["tv"].hold_s, 1),
            "rows_done": getattr(d["route"], "done_rows", None),
            "laps": getattr(d["route"], "laps", None),
            "link_sent": lk.sent if lk else 0,
            "link_lost": lk.lost if lk else 0,
            "link_received": lk.received if lk else 0,
            "link_echo_dropped": lk.echo_dropped if lk else 0,
            "link_age_dropped": lk.age_dropped if lk else 0,
            "link_oversize_dropped": lk.oversize_dropped if lk else 0,
            "claims": hf.took if hf else 0,
            "looks_confirmed": hf.confirmed_n if hf else 0,
            "looks_denied": hf.denied_n if hf else 0,
            "events": d["m"].log.events,
            "t": np.asarray(t_log, dtype=np.float64),
            "pos": np.asarray(pos_log, dtype=np.float64).reshape(-1, 3),
            "air": np.asarray(air_log, dtype=bool),
            "patrol": np.asarray(patrol_log, dtype=bool),
        }
    except Exception as exc:          # build()/tick()/barrier failures must still report once
        try:
            barrier.abort()
        except Exception:
            pass
        result = _worker_error(i, exc)
    finally:
        for lk in link_holder:
            lk.close()
        out_q.put(result if result is not None else _worker_error(i, RuntimeError("worker exited without a result")))


def run_udp(a, *, timeout: float | None = None, worker=_udp_worker) -> dict:
    """Run each drone in its own OS process communicating over localhost UdpLink."""
    port = a.udp_port if a.udp_port > 0 else pick_free_udp_port()
    ctx = mp.get_context("spawn")
    barrier = ctx.Barrier(a.drones)
    out_q = ctx.Queue()
    cfg_dict = vars(a).copy()
    wall0 = time.time()

    procs = [ctx.Process(target=worker, args=(i, cfg_dict, port, barrier, out_q)) for i in range(a.drones)]
    for p in procs:
        p.start()

    results: list[dict | None] = [None] * a.drones
    wait_s = float(timeout) if timeout is not None else max(120.0, float(a.minutes) * 60.0 * 2.0)
    deadline = time.monotonic() + wait_s
    got = 0
    while got < a.drones:
        rem = deadline - time.monotonic()
        if rem <= 0.0:
            try:
                barrier.abort()
            except Exception:
                pass
            break
        try:
            item = out_q.get(timeout=min(0.5, rem))
        except queue.Empty:
            # Fail fast if a worker died (e.g. SIGKILL / os._exit) without putting a result.
            if any(results[idx] is None and not p.is_alive() for idx, p in enumerate(procs)):
                try:
                    item = out_q.get_nowait()
                except queue.Empty:
                    try:
                        barrier.abort()
                    except Exception:
                        pass
                    break
                else:
                    results[item["i"]] = item
                    got += 1
            continue
        results[item["i"]] = item
        got += 1

    for i, p in enumerate(procs):
        p.join(timeout=10.0)
        if p.is_alive():
            p.terminate()
            p.join(timeout=5.0)
        if results[i] is None:
            results[i] = _worker_error(i, RuntimeError(f"worker {i} produced no result (exitcode={p.exitcode})"))
        elif p.exitcode not in (0, None) and not results[i].get("error"):
            results[i]["error"] = f"worker {i} exited with code {p.exitcode}"

    errors = [r["error"] for r in results if r and r.get("error")]
    if errors:
        raise RuntimeError("udp run failed: " + "; ".join(errors))

    # Reconstruct fleet-level truth metrics every tick (same formulas as single-process run()).
    n = int(a.size) + 1
    last_seen = np.zeros((n, n))
    gx, gy = np.meshgrid(np.arange(n) + 0.5, np.arange(n) + 0.5, indexing="ij")
    ages, age_t, cov_t = [], 0.0, 0.0
    min_sep, close = 1e9, 0
    failed = [f for r in results for f in r["failed"]]
    cam_dummy = type("_Cam", (), {"hfov": np.radians(sim_backend.forest.EYE_FOVY * 0.75 * 320 / 240)})()

    steps = min(len(r["pos"]) for r in results) if results else 0
    for p_idx in range(len(results)):
        pos_p = results[p_idx]["pos"][:steps]
        air_p = results[p_idx]["air"][:steps]
        for q_idx in range(p_idx + 1, len(results)):
            both = air_p & results[q_idx]["air"][:steps]
            if np.any(both):
                dists = np.linalg.norm(pos_p[both] - results[q_idx]["pos"][:steps][both], axis=1)
                min_sep = min(min_sep, float(dists.min()))
                close += int(np.sum(dists < TOO_CLOSE))

    if steps > 0:
        ts = results[0]["t"][:steps]
        for k in range(steps):
            t = float(ts[k])
            if t - cov_t >= 0.5:
                cov_t = t
                for r in results:
                    if r["patrol"][k]:
                        sx, sy, z = r["pos"][k]
                        rad = _footprint(np.array([0.0, 0.0, float(z)]), cam_dummy)
                        last_seen[np.hypot(gx - sx, gy - sy) < rad] = t
            if t - age_t >= 1.0 and t >= WARM:
                age_t = t
                ages.append(float((t - last_seen).mean()))

    first: dict[int, float] = {}
    reports = 0
    for r in results:
        for s in r["scored"]:
            reports += 1
            if s["target"] is not None:
                first[s["target"]] = 1.0
    targets = results[0]["targets"] or []
    found = {k: [0, 0] for k in MATCH}
    for i, tg in enumerate(targets):
        found[tg["kind"]][1] += 1
        found[tg["kind"]][0] += i in first
    hits = sum(s["target"] is not None for r in results for s in r["scored"])
    sim_s = min(r["sim_s"] for r in results) if results else 0.0

    return {
        "seed": a.seed,
        "mode": a.mode,
        "link": "udp",
        "udp_group": a.udp_group,
        "udp_port": port,
        "rate": a.rate,
        "drones": a.drones,
        "down": a.down,
        "sim_s": round(sim_s, 1),
        "wall_s": round(time.time() - wall0, 1),
        "failed": failed,
        "min_sep": round(min_sep, 2) if min_sep < 1e9 else None,
        "close": int(close),
        "charges": [r["charges"] for r in results],
        "mean_age": round(float(np.mean(ages)), 2) if ages else None,
        "found": {k: f"{x[0]}/{x[1]}" for k, x in found.items()},
        "found_n": sum(x[0] for x in found.values()),
        "targets": len(targets),
        "reports": reports,
        "repeat_reports": hits - len(first),
        "false": sum(s["target"] is None for r in results for s in r["scored"]),
        "suppressed": [r["suppressed"] for r in results],
        "holds": [r["holds"] for r in results],
        "hold_s": [r["hold_s"] for r in results],
        "rows_done": [r["rows_done"] for r in results],
        "laps": [r["laps"] for r in results],
        "link_sent": sum(r["link_sent"] for r in results),
        "link_lost": sum(r["link_lost"] for r in results),
        "link_received": sum(r["link_received"] for r in results),
        "link_echo_dropped": sum(r["link_echo_dropped"] for r in results),
        "link_age_dropped": sum(r["link_age_dropped"] for r in results),
        "link_oversize_dropped": sum(r.get("link_oversize_dropped", 0) for r in results),
        "handoff": bool(getattr(a, "handoff", False)),
        "claims": sum(r.get("claims", 0) for r in results),
        "looks_confirmed": sum(r.get("looks_confirmed", 0) for r in results),
        "looks_denied": sum(r.get("looks_denied", 0) for r in results),
        "events": [r["events"] for r in results],
    }


def _run_spec(spec: dict) -> dict:
    res = run(argparse.Namespace(**spec))
    res.pop("events", None)
    return res


def _down_window(minutes: float) -> tuple[float, float]:
    """Link-down interval. A 15 min run uses the same 300-600 s window as test 7; a shorter run uses the middle third."""
    span = minutes * 60.0
    if span >= 900.0:
        return (300.0, 600.0)
    return (span / 3.0, 2.0 * span / 3.0)


def _summarise(rows: list[dict]) -> dict:
    confirmed = sum(r["found_n"] for r in rows)
    targets = sum(r["targets"] for r in rows)
    tn = sum(r["t_confirm_n"] for r in rows)
    tsum = sum((r["t_confirm_s"] or 0.0) * r["t_confirm_n"] for r in rows)
    ages = [r["mean_age"] for r in rows if r["mean_age"] is not None]
    seps = [r["min_sep"] for r in rows if r["min_sep"] is not None]
    return {"runs": len(rows), "confirmed": confirmed, "targets": targets,
            "false": sum(r["false"] for r in rows),
            "t_confirm_s": round(tsum / tn, 2) if tn else None, "t_confirm_n": tn,
            "mean_age_s": round(float(np.mean(ages)), 2) if ages else None,
            "min_sep_m": round(min(seps), 2) if seps else None,
            "failures": sum(len(r["failed"]) for r in rows), "close": sum(r["close"] for r in rows),
            "claims": sum(r.get("claims", 0) for r in rows),
            "looks_confirmed": sum(r.get("looks_confirmed", 0) for r in rows),
            "looks_denied": sum(r.get("looks_denied", 0) for r in rows),
            "claimer_confirms": sum(r.get("claimer_confirms", 0) for r in rows),
            "claims_in_down": sum(r.get("claims_in_down", 0) for r in rows),
            "claims_started_in_down": sum(r.get("claims_started_in_down", 0) for r in rows),
            "confirms_in_down": sum(r.get("confirms_in_down", 0) for r in rows),
            "confirms_from_down": sum(r.get("confirms_from_down", 0) for r in rows),
            "confirm_t_max": (round(max(r["confirm_t_max"] for r in rows if r.get("confirm_t_max") is not None), 2)
                              if any(r.get("confirm_t_max") is not None for r in rows) else None)}


def handoff_report(argv: list[str]) -> None:
    """With and without hand-off, link up and link down, on dev seeds. Prints the comparison table."""
    ap = argparse.ArgumentParser(description="Compare sighting hand-off on dev seeds 10001 and up")
    ap.add_argument("handoff")
    ap.add_argument("--from-seed", type=int, default=10001, action=_SingleValueAction)
    ap.add_argument("--runs", type=int, default=8, action=_SingleValueAction)
    ap.add_argument("--minutes", type=float, default=15.0, action=_SingleValueAction)
    ap.add_argument("--drones", type=int, default=3, action=_SingleValueAction)
    ap.add_argument("--workers", type=int, default=1, action=_SingleValueAction)
    ap.add_argument("--down", type=float, nargs=2, default=None, metavar=("START", "END"),
                    help="link-down window in seconds (default 300 600 on a 15 min run, else the middle third)", action=_SingleValueAction)
    a = ap.parse_args(argv)
    if a.runs < 1 or a.drones < 1:
        ap.error("--runs and --drones must be at least 1")
    seeds = list(range(a.from_seed, a.from_seed + a.runs))
    if min(seeds) < 10001:
        raise SystemExit("handoff comparison uses dev seeds 10001 and up; 9900-9998 are finished tests")
    if a.down is not None and not (a.down[1] > a.down[0] >= 0):
        ap.error("--down needs 0 <= start < end")
    down = (float(a.down[0]), float(a.down[1])) if a.down is not None else _down_window(a.minutes)
    # (handoff, row_keep). "keep" is pad keep-out on the rows with no claims, so that cost can be told from the detours.
    modes = ((False, False), (False, True), (True, False))
    specs = []
    for seed in seeds:
        for handoff, row_keep in modes:
            for link_down in (None, list(down)):
                specs.append({"seed": seed, "mode": "team", "drones": a.drones, "minutes": a.minutes, "down": link_down,
                              "height": 6.5, "speed": 1.2, "size": 28.0, "fence": 8.0, "flight_time": 240.0,
                              "charge_time": 120.0, "name": None, "handoff": handoff, "row_keep": row_keep, "link": "sim"})
    if a.workers <= 1:
        rows = [_run_spec(s) for s in specs]
    else:
        with mp.get_context("spawn").Pool(a.workers) as pool:
            rows = pool.map(_run_spec, specs)
    order = ((False, False, False), (False, False, True), (False, True, False), (False, True, True),
             (True, False, False), (True, False, True))
    groups = {key: [] for key in order}
    for r in rows:
        groups[(bool(r["handoff"]), bool(r.get("row_keep", False)), bool(r["down"]))].append(r)
    labels = {(False, False, False): ("off", "up"), (False, False, True): ("off", "down"),
              (False, True, False): ("keep", "up"), (False, True, True): ("keep", "down"),
              (True, False, False): ("on", "up"), (True, False, True): ("on", "down")}
    summary = []
    for key in order:
        cell = _summarise(groups[key])
        cell["handoff"], cell["link"] = labels[key]
        cell["seeds"] = [r["seed"] for r in groups[key]]
        summary.append(cell)
    header = ("handoff", "link", "runs", "confirmed", "false", "t_confirm_s", "mean_age_s", "min_sep_m", "failures",
              "close", "claims", "looks_confirmed", "looks_denied", "claimer_confirms", "claims_in_down", "confirms_in_down")
    print(" ".join(f"{h:>16s}" for h in header))
    for cell in summary:
        vals = [cell["handoff"], cell["link"], cell["runs"], f"{cell['confirmed']}/{cell['targets']}", cell["false"],
                cell["t_confirm_s"], cell["mean_age_s"], cell["min_sep_m"], cell["failures"], cell["close"],
                cell["claims"], cell["looks_confirmed"], cell["looks_denied"], cell["claimer_confirms"],
                cell["claims_in_down"], cell["confirms_in_down"]]
        print(" ".join(f"{str(v):>16s}" for v in vals))
    out = {"seeds": seeds, "minutes": a.minutes, "drones": a.drones, "down": list(down), "summary": summary, "runs": rows}
    dest = OUT / "handoff" / f"compare_{seeds[0]}_{seeds[-1]}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1))
    print(f"wrote {dest}")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "score":
        ap = argparse.ArgumentParser()
        ap.add_argument("score")
        ap.add_argument("--test", type=int, required=True, action=_SingleValueAction)
        score(ap.parse_args().test)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "handoff":
        handoff_report(sys.argv[1:])
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=9900, action=_SingleValueAction)
    ap.add_argument("--mode", choices=("team", "alone"), default="team", action=_SingleValueAction)
    ap.add_argument("--link", choices=("sim", "udp"), default="sim", action=_SingleValueAction)
    ap.add_argument("--udp-group", default=DEFAULT_GROUP, action=_SingleValueAction)
    ap.add_argument("--udp-port", type=int, default=0, action=_SingleValueAction)
    ap.add_argument("--udp-loss", type=float, default=0.1, action=_SingleValueAction)
    ap.add_argument("--udp-delay", type=float, default=0.5, action=_SingleValueAction)
    ap.add_argument("--udp-reach", type=float, default=60.0, help="max radio range in m for --link udp (0 = unlimited)", action=_SingleValueAction)
    ap.add_argument("--rate", type=float, default=0.0, help="wall-clock sim speed multiplier for --link udp (0 = barrier-synced at <= udp-delay)", action=_SingleValueAction)
    ap.add_argument("--drones", type=int, default=3, action=_SingleValueAction)
    ap.add_argument("--minutes", type=float, default=15.0, action=_SingleValueAction)
    ap.add_argument("--down", type=float, nargs=2, default=None, action=_SingleValueAction)
    ap.add_argument("--handoff", action="store_true", help="hand unconfirmed sightings to the nearest drone that can afford the detour")
    ap.add_argument("--height", type=float, default=6.5, action=_SingleValueAction)
    ap.add_argument("--speed", type=float, default=1.2, action=_SingleValueAction)
    ap.add_argument("--size", type=float, default=28.0, action=_SingleValueAction)
    ap.add_argument("--fence", type=float, default=8.0, action=_SingleValueAction)
    ap.add_argument("--flight-time", type=float, default=240.0, action=_SingleValueAction)
    ap.add_argument("--charge-time", type=float, default=120.0, action=_SingleValueAction)
    ap.add_argument("--name", default=None, action=_SingleValueAction)
    ap.add_argument("--out", default=None, action=_SingleValueAction)
    a = ap.parse_args()
    if a.drones < 1:
        ap.error(f"--drones must be at least 1, not {a.drones}")
    a.name = a.name or fleet_name(a)
    res = run_udp(a) if a.link == "udp" else run(a)
    out = OUT / (a.out or "") / f"{a.name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "events"}))


TEST7 = range(9991, 9999)


def score(test: int) -> None:
    if test != 7:
        raise SystemExit("only test 7")
    d = OUT / "test7"
    R = {m: [json.loads((d / f"{m}3_{s}.json").read_text()) for s in TEST7] for m in ("team", "alone", "team_down")}
    team, alone, down = R["team"], R["alone"], R["team_down"]
    bad = [(r["mode"], r["seed"], r["failed"], r["close"]) for r in team + down if r["failed"] or r["close"]]
    cyc = all(min(r["charges"]) >= 2 for r in team)
    age = lambda rs: sum(r["mean_age"] for r in rs)
    cover, drop = age(team) / age(alone), age(down) / age(alone)
    found = sum(r["found_n"] for r in team) / sum(r["targets"] for r in team)
    res = {"SAFE": not bad, "CYCLE": cyc, "COVERS": cover <= 0.95, "DROP": drop <= 1.0, "FINDS": found >= 0.9,
           "age_ratio": round(cover, 3), "down_ratio": round(drop, 3), "found": round(found, 3), "unsafe": bad,
           "per_seed": [[r["seed"], r["mean_age"], q["mean_age"], w["mean_age"]] for r, q, w in zip(team, alone, down)],
           "min_sep": {m: [r["min_sep"] for r in rs] for m, rs in R.items()}, "charges_team": [r["charges"] for r in team],
           "repeat_reports": {m: sum(r["repeat_reports"] for r in rs) for m, rs in R.items()},
           "holds": [sum(r["holds"]) for r in team], "link_lost": round(sum(r["link_lost"] for r in team) / max(sum(r["link_sent"] for r in team), 1), 3)}
    (d / "score.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    print(f"{sum(res[k] for k in ('SAFE', 'CYCLE', 'COVERS', 'DROP', 'FINDS'))} of 5")


if __name__ == "__main__":
    main()
