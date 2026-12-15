"""Run the whole autonomous patrol in the simulator: dock -> patrol -> finds -> home -> charge -> out again.

    python -m autonomy.run_sim --seed 9901 --minutes 10                 # from drone/: plain steering, GPS on
    python -m autonomy.run_sim --seed 9901 --minutes 10 --steer brain   # the connectome turns
    python -m autonomy.run_sim --seed 9901 --minutes 10 --no-gps        # own motion sensing only
    python -m autonomy.run_sim --seed 9901 --minutes 10 --gps-lost-at 120

Scores only from the simulator's truth, which the drone never sees: finds vs the real targets, position error of the
estimate, how much of the forest the down camera covered, charges, missed landings, crashes. JSON on the last line,
events in runs/autonomy/<name>.jsonl. Detection here is a stand-in (sim_backend.SimTruthDetector).

Rules, fixed 2026-11-05 before any test seed ran. Tuned on dev seed 9900 only. NUMBA_NUM_THREADS=2, --flight-time 240 --charge-time 120.
Test 1, seeds 9911-9918, 10 min, plain steering, into runs/autonomy/test1/: GPS (g), --no-gps (n), --gps-lost-at 120 (l).
    SAFE       no failure (crash, empty battery, emergency landing) in any of the 24 runs
    CYCLE      every g run docks and charges at least twice; at least 7 of 8 n runs too
    FINDS      g finds at least 90% of all targets, pooled; at most 8 false finds over the 8 g runs
    ACCURATE   g position error, median of the runs' medians, at most 1.5 m
    GPS_HELPS  n error at least 1.5x g error on at least 7 of 8 seeds
Test 2, seeds 9921-9928, 6 min, GPS, into runs/autonomy/test2/: brain (b), brain --rewire (r); plain (p) reported only.
    SAFE       no failure in the 8 b runs
    STEERS     b route progress at least 0.4 laps more than r on average, and more on at least 6 of 8 seeds
    FINDS      b finds at least 90% of all targets, pooled
    Decided 11-28 (user), before any test 2 seed ran: the dock light is ON (the default since test 4). Rules unchanged. With GPS on
    the light only sharpens the position, and the route's goals don't depend on it, so STEERS still measures the steering.
RESULT test 2 (11-28 to 12-01, light on): 2 of 3. SAFE PASS (8 of 8 brain runs clean, each charged once). STEERS PASS: brain route
progress 1.00 on all 8 vs scrambled 0.28-0.40 (mean +0.67, 8 of 8). FINDS MISSED by one target: brain 50 of 56 (89.3%, bar 90%;
fire 8/8, people 16/16, animals 26/32, the moving ones), 0 false. Reported: plain steering 1.23-1.30 laps, 54 of 56 (96%), no failures, so
the brain flies the route a bit slower than our plain controller and the drone covers less. Scrambled: all 8 failed (4 empty battery,
2 emergency landings, 2 crashes), found 43%. The brain-steered runs were 6 saved on 11-28 and
2 on 12-01 with no code change between (the session that ran them ended mid-test).
Result test 1 (11-05): 2 of 5. GPS runs all clean (8/8 two charges, 96% found, 0 false, 1.27 m); no-GPS and GPS-lost left the world on 14 of 16
(own-motion error ~4-5 m carried them past the patrol edge). Fixed on dev seed 9900: geofence with waypoints pulled in by 3 sigma + 1 m,
go home at sigma 4 m, faster-growing own-motion uncertainty, pad search climbs to 12 m first, 8 m fence buffer.
Test 3, seeds 9931-9938, 10 min, plain, into runs/autonomy/test3/, tags g, n, l as test 1. The same five rules, plus
    FENCE      no run leaves the fence (part of SAFE: leaving it is a failure)
Result test 3 (11-05), NOT COMPLETE: g9938 missing (stopped by the user), so `score --test 3` fails until it runs. The three batches were
mistakenly run at the same time (plain sim has no brain and no timing dependence, so per-seed results shouldn't change; g9933 was rerun).
Already decided by the 23 runs there: SAFE MISSED (no-GPS 4 of 8 failed: 2 emergency landings, 1 crash in an emergency landing, 1 empty
battery; GPS-lost 1 of 8 empty battery). GPS runs, 7 of 8 done: 0 failures, two charges each, 1.06-1.41 m median error, 0 false finds.
Cause of the failures: a no-GPS drone whose home estimate is off by more than the camera's view from 12 m searches for the pad until the
battery is flat (n9932 searched 146 s from 65% to 3%). Nothing caps the search by battery. Test 2 (brain vs scrambled) not run.
Completed 11-28: g9938 run, and n9932-n9938 rerun because their JSON had never been saved (each event log came out byte-identical
to the 11-05 one, so the plain sim is deterministic and the reruns are the same flights). RESULT test 3: 4 of 6. SAFE MISSED (5 failures:
no-GPS 2 emergency landings, 1 crash, 1 empty battery; GPS-lost 1 empty battery), CYCLE MISSED (no-GPS 4 of 8 charged twice), FINDS
PASS (98%, 0 false), ACCURATE PASS (1.12 m), GPS_HELPS PASS (8 of 8), FENCE PASS (no run left it).
Fixes 11-28 (dev seed 9900 only): a light on the dock (beacon.py, sim stand-in SimBeacon) that gives a position fix from up to 35 m,
and a battery cap on the pad search (MissionConfig.give_up: no pad in view at 8% -> controlled landing where it is, still a failure).
Test 4, seeds 9941-9948, 10 min, plain, into runs/autonomy/test4/, tags g, n, l as test 1, plus nb = --no-gps --no-beacon (reported
only: the same flights without the light, to show whether the light does the work). Rules fixed 11-28 before any test seed ran:
    SAFE       no failure (crash, empty battery, emergency landing, leaving the fence) in any of the 24 g, n, l runs
    CYCLE      every g run docks and charges at least twice; at least 7 of 8 n runs too
    FINDS      g finds at least 90% of all targets, pooled; at most 8 false finds over the 8 g runs
    ACCURATE   g position error, median of the runs' medians, at most 1.5 m
Reported, not gated: GPS_HELPS (the light is meant to shrink that gap), n and nb failures, finds, error and pad-search time.
RESULT test 4 (11-28): 4 of 4 PASS. 24 of 24 g, n, l runs clean, every one charged twice, no pad search needed in any of them.
g 100% found, 0 false, 1.2 m median error; n 89% found, 2.0 m; l 95%, 1.7 m. Reported: GPS_HELPS still true (n 1.6-2.2x g).
nb (no GPS, no light): 1 of 8 failed (nb9947: home estimate 5 m off, searched 142 s, ran flat), the other 7 went home "lost" 4 times
each and found 77%. With the light, no-GPS runs go home on battery, not because they're lost. Bug found by nb9947 and fixed after
the test: the 8% give-up ignored height (12 m at 0.4 m/s is 12% of a battery); it now counts the climb down. Rechecked on nb9947
(seen, so not a test): it gives up at 22% and lands under control, but in the trees, so it still crashes. The cap only softens the
failure; the light is what brings it home.
Landing on real pixels (12-01, `--pad aruco`): the pad is a white board with two printed ArUco markers (0.8 m, read from 12-14 m, and
0.12 m on the touchdown spot for the last metre), rendered by the down camera at 640 x 480, 10 frames a second, and read by
land.ArucoPadFinder with the drone's roll and pitch (without them a 5 degree lean at 6 m read 0.5 m off), wrapped in TrackedPad
(keeps a sighting for 0.5 s, 4 s below 1.2 m). The board's big marker faces away from the nearest tree (a crown hid it on 9901). Dev
seeds 9900-9903 only. The give-up cap was eased on dev (see mission.py), which tests 1-4 didn't depend on (no n/g/l run searched).
Test 5, seeds 9951-9958, 10 min, plain, --pad aruco, light on, into runs/autonomy/test5/: tags g, n, l as test 1, plus tg = GPS with the
stand-in pad finder (reported only, to compare). Rules fixed 12-01 before any test seed ran:
    SAFE       no failure (crash, empty battery, emergency landing, leaving the fence) in any of the 24 g, n, l runs
    CYCLE      every g run docks and charges at least twice; at least 7 of 8 n runs too
    DOCKS      at most 2 missed touchdowns (landed off the contacts and took off again) over the 24 runs
    FINDS      g finds at least 90% of all targets, pooled; at most 8 false finds over the 8 g runs
    ACCURATE   g position error, median of the runs' medians, at most 1.5 m
Reported, not gated: time in LAND, touchdown error, pad-search time, GPS_HELPS, the tg runs.
RESULT test 5 (12-01): 4 of 5. Landing by camera worked every time: 47 dockings over the 24 runs, 0 missed touchdowns, touchdown
4-7 cm from the spot (stand-in tg 4-5 cm), LAND 31-34 s like the stand-in's 33-34 s, no pad search. CYCLE, DOCKS, FINDS (93%, 0 false),
ACCURATE (1.24 m) PASS. SAFE MISSED: n9954 left the fence 43 s into its second patrol. Not the landing: re-flown with the stand-in
pad finder it leaves the fence the same way (13.3 m off). Its own-motion speed read ~25% low (41 m flown, 32 m counted, a rare draw
of the 8% scale + 0.1 m/s bias model) while it flew away from the dock, so the forward camera never saw the light (0 fixes), and its
uncertainty said 3.4 m when it was 12.6 m off, under max_sigma 4, so nothing sent it home. Open: look back at the light now and then
when uncertain, and an uncertainty that grows with the speed it can't check. Reported: GPS_HELPS false this time (n 1.45-2.13 m).
No-GPS drift fix (12-01, dev seeds 9900-9903 plus n9954 from test 5, which is no longer fresh): the localizer adds an along-path error
(scale_drift, 12% of the distance flown since the last fix) so its uncertainty is honest when speed can't be checked, and the patrol stops
to turn toward home and read the dock light when unsure (MissionConfig.look_*). Both ours. --old-drift turns both off and reproduces
test 5's n9954 byte for byte. Dev: n9954 now 12 looks, all seen, max error 5.2 m (was 12.6, out of the fence); 9900-9903 clean.
Test 6, 10 min, plain, --pad aruco, light on, into runs/autonomy/test6/: g and l on seeds 9961-9968, n on seeds 9961-9984 (24, since
the failure it fixes was 1 in 8), plus o = n with --old-drift on the same 24 (reported only). Rules fixed 12-01 before any test seed ran:
    SAFE       no failure (crash, empty battery, emergency landing, leaving the fence) in any of the 40 g, l, n runs
    CYCLE      every g run docks and charges at least twice; at least 22 of the 24 n runs too
    DOCKS      at most 3 missed touchdowns over the 40 runs
    FINDS      g finds at least 90% of all targets, pooled; at most 8 false finds over the 8 g runs
    ACCURATE   g position error, median of the runs' medians, at most 1.5 m
    HONEST     n: true error over 3 x the claimed uncertainty in at most 2% of the pooled 0.5 s samples
Reported, not gated: n finds and errors, looks, the o runs (failures, HONEST's number, finds).
RESULT test 6 (12-01): PASSED 6 of 6. 40 of 40 runs clean (no crash, flat battery or fence exit), 81 dockings by camera, 0 missed
touchdowns; every n run charged at least twice (24/24). FINDS g 98.2%, 0 false; ACCURATE g 1.09 m; HONEST 0.03% of n samples over
3 sigma. Reported: n 12-15 looks a run, 314 of 317 saw the light; n max error 3.7-7.3 m (median ~5.1); n finds 91.7%. The o runs
(old filter, no looks) were also clean on these 24 seeds (0.01% over 3 sigma, finds 93.5%) but strayed further (max error 4.3-8.4 m,
median ~6.5): n9954's 1-in-8 failure did not recur here, so this test shows the fix holds, not that the old filter fails often.
The looks cost ~2 points of finds (patrol time spent turning).
    python -m autonomy.run_sim score --test 1      (or --test 2, --test 3, --test 4, --test 5, --test 6)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

os.environ.setdefault("NUMBA_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

import numpy as np  # noqa: E402

from .energy import EnergyPolicy  # noqa: E402
from .land import ArucoPadFinder, TrackedPad  # noqa: E402
from .localize import FusedLocalizer  # noqa: E402
from .mission import Mission, MissionConfig  # noqa: E402
from .patrol import Lawnmower  # noqa: E402
from .report import Reporter  # noqa: E402
from .sim_backend import GAP, HERE, SimPadFinder, SimTruthDetector, _footprint, sim_hardware  # noqa: E402
from .steer import BrainSteer, PlainSteer  # noqa: E402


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


OUT = HERE / "runs" / "autonomy"


class ScoredReporter(Reporter):
    """Scores each find against the truth at the moment it's confirmed (animals move). The drone never sees this."""

    def __init__(self, path, world):
        super().__init__(path)
        self.world, self.scored = world, []

    def _emit(self, f: dict) -> None:
        super()._emit(f)
        best = None
        for i, t in enumerate(self.world.targets):
            if t["kind"] == f["kind"]:
                d = float(np.hypot(*(t["pos"] - self.world.home - (f["x"], f["y"]))))
                if d < MATCH[t["kind"]] and (best is None or d < best[1]):
                    best = (i, d)
        self.scored.append({"id": f["id"], "kind": f["kind"], "target": None if best is None else best[0], "error_m": None if best is None else round(best[1], 2)})
MATCH = {"fire": 6.0, "person": 6.0, "animal": 12.0}    # m: a find this close to a real one of its kind counts


def run(a, on_tick=None) -> dict:
    """on_tick(mission, hw, world, vehicle, reporter, route) after every tick (film.py's camera); returning True ends the run."""
    hw, world, v = sim_hardware(a.seed, a.flight_time, a.charge_time, gps=not a.no_gps, gps_lost_at=a.gps_lost_at, wind=a.wind, film=getattr(a, "film", False),
                             beacon=not getattr(a, "no_beacon", False), camera=(640, 480, 10.0) if getattr(a, "pad", "truth") == "aruco" else None)
    cfg = MissionConfig(height=a.height, fence=(-a.fence, -a.fence, a.size + a.fence, a.size + a.fence))
    swath = 2 * _footprint(np.array([0, 0, a.height]), hw.down_camera) * 0.8
    route = Lawnmower(0.0, 0.0, a.size, a.size, swath)
    steer = BrainSteer(a.seed, speed=a.speed, rewire=a.rewire) if a.steer == "brain" else PlainSteer(speed=a.speed)
    energy = EnergyPolicy(flight_time=a.flight_time, cruise=a.speed)
    name = a.name or f"{a.steer}{'_nogps' if a.no_gps else ''}{a.seed}"
    rep = ScoredReporter(OUT / f"{name}.jsonl", world)
    det = SimTruthDetector(world, v, hw.down_camera, a.seed)
    pad = TrackedPad(ArucoPadFinder({0: (-GAP, 0.0), 1: (0.0, 0.0)})) if getattr(a, "pad", "truth") == "aruco" else SimPadFinder(world, hw.down_camera, a.seed)
    if getattr(a, "old_drift", False):                       # before 12-01: no along-path error, no looking back at the light
        cfg.look_sigma = 1e9
    m = Mission(hw, FusedLocalizer(scale_drift=0.0 if getattr(a, "old_drift", False) else None), route, steer, energy, [det], pad, rep, cfg)

    cells = np.zeros((int(a.size) + 1, int(a.size) + 1), bool)
    err, err_t, wall0, next_print, over = [], 0.0, time.time(), 60.0, 0
    min_battery, failed = 1.0, None
    while v.t < a.minutes * 60:
        m.tick()
        min_battery = min(min_battery, hw.battery.charge)
        true = world.pos[:2] - world.home
        outside = cfg.fence is not None and not (cfg.fence[0] <= true[0] <= cfg.fence[2] and cfg.fence[1] <= true[1] <= cfg.fence[3])
        if v.crashed() or outside or hw.battery.charge <= 0 or m.state == "DOWN":
            why = "left fence" if outside else "crash" if v.crashed() else "battery empty" if hw.battery.charge <= 0 else "emergency landing"
            rep.log("end", t=v.t, state=m.state, why=why)
            failed = why
            break
        if m.state in ("PATROL", "RETURN") and v.t - err_t >= 0.5:
            err_t = v.t
            true = world.pos[:2] - world.home
            err.append(float(np.hypot(*(m.pose.xy - true))))
            over += err[-1] > 3 * m.pose.sigma
            if world.pos[2] > 3:
                r = _footprint(world.pos, hw.down_camera)
                gx, gy = np.meshgrid(np.arange(cells.shape[0]), np.arange(cells.shape[1]), indexing="ij")
                cells |= np.hypot(gx + 0.5 - true[0], gy + 0.5 - true[1]) < r
        if on_tick is not None and on_tick(m, hw, world, v, rep, route):
            break
        if v.t >= next_print:
            next_print += 60
            lvl = hw.battery.level()
            print(f"  t {v.t:5.0f} s  {m.state:7s} battery {f'{lvl:.2f}' if lvl is not None else '?'}  route {route.progress:.2f}  finds {len(rep.confirmed())}  "
                  f"err {err[-1] if err else 0:.1f} m  wall {time.time() - wall0:.0f} s", flush=True)

    finds = rep.confirmed()
    hit = {s["target"] for s in rep.scored if s["target"] is not None}
    found = {k: [0, 0] for k in MATCH}
    for i, t in enumerate(world.targets):
        found[t["kind"]][1] += 1
        found[t["kind"]][0] += i in hit
    false = sum(s["target"] is None for s in rep.scored)
    errs = [s["error_m"] for s in rep.scored if s["error_m"] is not None]
    wall = time.time() - wall0
    return {"seed": a.seed, "steer": a.steer, "rewired": a.rewire, "gps": not a.no_gps, "gps_lost_at": a.gps_lost_at, "sim_s": round(v.t, 1),
            "wall_s": round(wall, 1), "x_realtime": round(v.t / max(wall, 1e-6), 2), "crashed": v.crashed(), "failed": failed, "charges": m.log.charges,
            "landings_missed": m.log.landings_missed, "pad_error_m": None if v.pad_error is None else round(v.pad_error, 2),
            "returns": m.log.returns, "route_progress": round(route.progress, 2), "coverage": round(float(cells.mean()), 3),
            "pos_err_median": round(float(np.median(err)), 2) if err else None, "pos_err_max": round(float(np.max(err)), 2) if err else None,
            "found": {k: f"{x[0]}/{x[1]}" for k, x in found.items()}, "false_finds": int(false), "finds": len(finds), "find_err_median": round(float(np.median(errs)), 2) if errs else None,
            "battery_min": round(min_battery, 3), "beacon": hw.beacon is not None, "beacon_fixes": m.log.beacon_fixes,
            "beacon_rejected": m.log.beacon_rejected, "pad_search_s": round(m.log.search_s, 1), "looks": m.log.looks, "looks_seen": m.log.looks_seen,
            "err_samples": len(err), "err_over_3sigma": int(over),
            "state_s": {k: round(x, 1) for k, x in m.log.state_time.items()}, "events": m.log.events}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=9900, action=_SingleValueAction)
    ap.add_argument("--minutes", type=float, default=10.0, action=_SingleValueAction)
    ap.add_argument("--steer", choices=("plain", "brain"), default="plain", action=_SingleValueAction)
    ap.add_argument("--rewire", action="store_true")
    ap.add_argument("--no-gps", action="store_true")
    ap.add_argument("--gps-lost-at", type=float, default=None, action=_SingleValueAction)
    ap.add_argument("--wind", action="store_true")
    ap.add_argument("--no-beacon", action="store_true", help="no light on the dock (tests 1-3 had none)")
    ap.add_argument("--old-drift", action="store_true", help="the localizer and patrol before 12-01 (no along-path error, no look-back)")
    ap.add_argument("--pad", choices=("truth", "aruco"), default="truth", help="aruco: land on the real down-camera picture (640 x 480, 10 fps)", action=_SingleValueAction)
    ap.add_argument("--height", type=float, default=6.5, action=_SingleValueAction)
    ap.add_argument("--speed", type=float, default=1.2, action=_SingleValueAction)
    ap.add_argument("--size", type=float, default=28.0, help="m: side of the square patrolled, from home", action=_SingleValueAction)
    ap.add_argument("--flight-time", type=float, default=240.0, help="s on a full battery (Crazyflie ~420); short so a 10 min run charges", action=_SingleValueAction)
    ap.add_argument("--charge-time", type=float, default=120.0, help="s from empty to full (real: 40 min; short so runs stay short)", action=_SingleValueAction)
    ap.add_argument("--fence", type=float, default=8.0, help="m of geofence buffer round the patrol area (sim world allows ~13)", action=_SingleValueAction)
    ap.add_argument("--name", default=None, action=_SingleValueAction)
    ap.add_argument("--folder", default=None, help="save the JSON into runs/autonomy/<folder>/<name>.json", action=_SingleValueAction)
    if len(sys.argv) > 1 and sys.argv[1] == "score":
        sp = argparse.ArgumentParser()
        sp.add_argument("score")
        sp.add_argument("--test", type=int, required=True, action=_SingleValueAction)
        score(sp.parse_args().test)
        return
    a = ap.parse_args()
    res = run(a)
    if a.folder:
        d = OUT / a.folder
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{a.name or res['steer'] + str(a.seed)}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res))


def score(test: int) -> None:
    d = OUT / f"test{test}"
    load = lambda tag, seed: json.loads((d / f"{tag}{seed}.json").read_text())   # noqa: E731
    def pooled(rs):
        got = tot = 0
        for r in rs:
            for x in r["found"].values():
                a_, b_ = map(int, x.split("/"))
                got, tot = got + a_, tot + b_
        return got / max(tot, 1)
    if test == 6:
        g8, n24 = range(9961, 9969), range(9961, 9985)
        g, l = ([load(t, s_) for s_ in g8] for t in "gl")
        n, o = ([load(t, s_) for s_ in n24] for t in "no")
        frac = lambda rs: round(sum(r["err_over_3sigma"] for r in rs) / max(1, sum(r["err_samples"] for r in rs)), 4)   # noqa: E731
        out = {"g_err": [r["pos_err_median"] for r in g], "n_err": [r["pos_err_median"] for r in n], "g_found": round(pooled(g), 3),
               "n_found": round(pooled(n), 3), "l_found": round(pooled(l), 3), "g_false": sum(r["false_finds"] for r in g),
               "charges": {t: [r["charges"] for r in rs] for t, rs in zip("gln", (g, l, n))},
               "failures": [(r["seed"], r["failed"]) for r in g + l + n if r["failed"]], "n_over_3sigma": frac(n),
               "missed": sum(r["landings_missed"] for r in g + l + n)}
        out["rules"] = {"SAFE": not out["failures"], "CYCLE": all(c >= 2 for c in out["charges"]["g"]) and sum(c >= 2 for c in out["charges"]["n"]) >= 22,
                        "DOCKS": out["missed"] <= 3, "FINDS": out["g_found"] >= 0.9 and out["g_false"] <= 8,
                        "ACCURATE": float(np.median(out["g_err"])) <= 1.5, "HONEST": out["n_over_3sigma"] <= 0.02}
        out["reported"] = {"n_looks": [(r["looks"], r["looks_seen"]) for r in n], "n_err_max": [r["pos_err_max"] for r in n],
                           "old": {"failures": [(r["seed"], r["failed"]) for r in o if r["failed"]], "over_3sigma": frac(o), "found": round(pooled(o), 3),
                                   "err_max": [r["pos_err_max"] for r in o]}}
        (d / "score.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out))
        return
    if test in (1, 3, 4, 5):
        seeds = {1: range(9911, 9919), 3: range(9931, 9939), 4: range(9941, 9949), 5: range(9951, 9959)}[test]
        g, n, l = ([load(t, s) for s in seeds] for t in "gnl")
        ge, ne = [r["pos_err_median"] for r in g], [r["pos_err_median"] for r in n]
        out = {"g_err": ge, "n_err": ne, "l_err": [r["pos_err_median"] for r in l], "g_found": round(pooled(g), 3), "n_found": round(pooled(n), 3), "l_found": round(pooled(l), 3),
               "g_false": sum(r["false_finds"] for r in g), "charges": {t: [r["charges"] for r in rs] for t, rs in zip("gnl", (g, n, l))},
               "failures": [r["failed"] for r in g + n + l if r["failed"]]}
        out["rules"] = {"SAFE": not out["failures"], "CYCLE": all(c >= 2 for c in out["charges"]["g"]) and sum(c >= 2 for c in out["charges"]["n"]) >= 7,
                        "FINDS": out["g_found"] >= 0.9 and out["g_false"] <= 8, "ACCURATE": float(np.median(ge)) <= 1.5,
                        "GPS_HELPS": sum(b >= 1.5 * a_ for a_, b in zip(ge, ne)) >= 7}
        if test == 5:
            allr = g + n + l
            out["rules"]["DOCKS"] = sum(r["landings_missed"] for r in allr) <= 2
            tg = [load("tg", s_) for s_ in seeds]
            out["reported"] = {"GPS_HELPS": out["rules"].pop("GPS_HELPS"), "landings_missed": [r["landings_missed"] for r in allr],
                               "land_s": {t: [r["state_s"].get("LAND") for r in rs] for t, rs in zip(("g", "n", "l", "tg"), (g, n, l, tg))},
                               "pad_error_m": {t: [r["pad_error_m"] for r in rs] for t, rs in zip(("g", "n", "l", "tg"), (g, n, l, tg))},
                               "pad_search_s": {t: [r.get("pad_search_s") for r in rs] for t, rs in zip("gnl", (g, n, l))},
                               "tg": {"failures": [r["failed"] for r in tg if r["failed"]], "charges": [r["charges"] for r in tg]}}
        if test == 3:
            out["rules"]["FENCE"] = "left fence" not in out["failures"]
        if test == 4:
            out["reported"] = {"GPS_HELPS": out["rules"].pop("GPS_HELPS"), "pad_search_s": {t: [r.get("pad_search_s") for r in rs] for t, rs in zip("gnl", (g, n, l))},
                               "n_failures": [r["failed"] for r in n if r["failed"]]}
            nb = [load("nb", s_) for s_ in seeds]
            out["reported"]["nb"] = {"err": [r["pos_err_median"] for r in nb], "found": round(pooled(nb), 3), "charges": [r["charges"] for r in nb],
                                     "failures": [r["failed"] for r in nb if r["failed"]], "pad_search_s": [r.get("pad_search_s") for r in nb]}
    else:
        seeds = range(9921, 9929)
        b, r, p = ([load(t, s) for s in seeds] for t in "brp")
        bp, rp = [x["route_progress"] for x in b], [x["route_progress"] for x in r]
        out = {"b_progress": bp, "r_progress": rp, "p_progress": [x["route_progress"] for x in p], "b_found": round(pooled(b), 3), "r_found": round(pooled(r), 3),
               "b_err": [x["pos_err_median"] for x in b], "failures": {t: [x["failed"] for x in rs if x["failed"]] for t, rs in zip("brp", (b, r, p))}}
        out["rules"] = {"SAFE": not out["failures"]["b"], "STEERS": float(np.mean(bp) - np.mean(rp)) >= 0.4 and sum(x > y for x, y in zip(bp, rp)) >= 6,
                        "FINDS": out["b_found"] >= 0.9}
    (d / "score.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
