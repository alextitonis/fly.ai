"""The patrol mission flying a PX4 flight controller over MAVLink (mav_backend.py). First target: PX4 SITL with its built-in
SIH quadrotor (no Gazebo, no window), in WSL:

    # in WSL (once): git clone --depth 1 --branch v1.15.4 --recurse-submodules --shallow-submodules PX4-Autopilot ~/px4
    #   pip3 install --user ninja empy==3.3.4 pyros-genmsg kconfiglib jsonschema future packaging toml pyserial
    #   (a shallow clone needs: cd platforms/nuttx/NuttX/nuttx && git tag nuttx-11.0.0), then make px4_sitl_default
    # in WSL, each run:  cd ~/px4/build/px4_sitl_default/rootfs &&
    #   PX4_SIM_MODEL=sihsim_quadx PX4_SIMULATOR=sihsim PX4_SIM_SPEED_FACTOR=4 ../bin/px4 -d ../etc
    python -m autonomy.run_px4 --address udpout:<WSL IP>:14580 --minutes 10     # PX4 answers whoever talks to it first
    python -m autonomy.run_px4 score --test 8

The same Mission, FusedLocalizer, Lawnmower, PlainSteer, EnergyPolicy and Lander as run_sim.py; only the hardware classes
change. No trees and no camera in SIH: the pad finder is a stand-in and there are no detectors.
Each run sets the SITL parameters it needs (setup()): the sim battery drains over --flight-time s and refills on the dock
(PX4's sim battery refills when disarmed, which stands in for charging), and low-battery / RC-loss / link-loss failsafes
are off because the mission handles battery itself and SITL has no RC.

Checked from PX4's own position estimate (SIH's is near perfect; it is not ground truth): fence, landing error, route.

Dev 12-03 (runs/autonomy/px4/dev_*): it flies the patrol, returns on battery and docks. Two fixes on the way: the Lander's
8 cm touchdown circle never came (PX4 circles the pad 0.3-0.5 m; now touch_dist 0.3 m here, the sim keeps 0.08), and at
0.36 m up the pad left the camera's 0.25 m view, so the mission climbed to 12 m to search (3 min; now TrackedPad, as the
ArUco runs use). Then dev_x4b: 10 min, 2 dockings 0.39-0.41 m off centre, 28 s a landing, 3.8 laps, battery min 12%.

Test 8, rules fixed 12-03 before it ran: 4 runs, a fresh PX4 SITL (SIH quad, 4x speed) each, 15 min, 20 m area, 6.5 m up,
1.2 m/s, 180 s flight time, test8_1..4 in runs/autonomy/px4/.
    FLIES    no failure in any run: leaving the fence, leaving OFFBOARD, an emergency landing, the link stalling
    CYCLE    every run docks at least 3 times and the battery never goes under 5%
    DOCKS    every landing within 0.5 m of the pad (MavDock's contacts), no landing missed
    TRACKS   the mission's own estimate within 1.5 m of PX4's at every patrol sample
Reported, no rule: laps, landing time, landing errors.
RESULT test 8 (12-03): 1 of 4 (TRACKS only). FLIES: run 4 left the fence, turning for home at the west edge it slid 4.9 m
past the area (other runs' turns 1.3-2.5 m). CYCLE: run 4 ended early (1 docking); the rest docked 3 times, battery min 9-11%.
DOCKS: 5 missed landings in runs 2-3 (up to 1.43 m off). Cause: below 1.2 m the lander sends climb 0 and expects the vehicle
to hold height, as the sim's controller does; PX4 held zero vertical speed on its own estimate, which drifts, so the drone
sank 0.35 m onto the ground off the pad; then AUTO.LAND drifted further. TRACKS: estimate within 0.45-0.57 m of PX4's.

Fixed after test 8: climb moves a height target held against the rangefinder (MavVehicle._up), and touchdown is straight
down then disarm, no AUTO.LAND. Dev (dev2_1, dev2_2, dev3_1, 15 min each): 12 dockings, 0 missed, 0.05-0.46 m, no
failures; turns still go up to 2.4 m past the area. Tried and dropped: holding forward speed back until it faces the goal
(cos^3) - same overshoot, fewer laps. Battery: PX4's first reading after disarm dips (3% once, 40% 0.5 s later), so
battery_min now counts only time off the dock.

Test 9, rules fixed 12-03 before it ran: test 8's rules and setup unchanged (battery floor off the dock), test9_1..4.
RESULT test 9 (run 12-10 on that day's code; a 12-03 start died after arming in run 2 with an empty log and is kept in
runs/autonomy/px4/old_test9_1203/): PASSED 4 of 4. FLIES: no failure in any run. CYCLE: 4/4/4/3 dockings, battery min 10-11%.
DOCKS: 15 landings, 0 missed, 0.07-0.50 m off (median 0.22; max 0.498, right under the 0.5 m line). TRACKS: estimate within
0.53-0.77 m of PX4's. 5.0-6.0 laps, ~250 s wall per 15 min (3.6x). Each run: a fresh SITL (parameters.bson and dataman removed).
Dev 12-10, after test 9, trying to pull landings further inside 0.5 m (8 min each, runs/autonomy/px4/dev4_*, dev5_*):
  --face 3 (turn to face the pad first), touch 0.15 / centred 0.4: gain 0.5 one landing 0.16 m and one run that never landed in
  311 s; gain 0.8 landings 0.34, 0.06, 0.34 m. --lateral (slides onto the pad, Command.left), gain 0.6: touch 0.15 landings 0.23,
  0.21, 0.18 m but 114-138 s in LAND per run; touch 0.10 never landed (310 s). PX4's velocity hold on its own estimate wanders
  ~0.2 m, so no approach got under that, and the tighter ones cost minutes of battery. Defaults unchanged (touch 0.3, face 1,
  not lateral); the options stay for real hardware, where a camera pad fix and a position hold would change this.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from .core import Hardware  # noqa: E402
from .energy import EnergyPolicy  # noqa: E402
from .land import Lander, TrackedPad  # noqa: E402
from .localize import FusedLocalizer  # noqa: E402
from .mav_backend import MavBattery, MavDock, MavGps, MavLinkIO, MavMotion, MavPadFinder, MavVehicle  # noqa: E402
from .mission import Mission, MissionConfig  # noqa: E402
from .patrol import Lawnmower  # noqa: E402
from .report import Reporter  # noqa: E402
from .steer import PlainSteer  # noqa: E402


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


OUT = Path(__file__).resolve().parents[1] / "runs" / "autonomy" / "px4"


def setup(io: MavLinkIO, flight_time: float) -> None:
    for name, value in [("SIM_BAT_DRAIN", float(flight_time)), ("SIM_BAT_MIN_PCT", 2.0), ("COM_LOW_BAT_ACT", 0), ("NAV_RCL_ACT", 0),
                        ("NAV_DLL_ACT", 0), ("COM_RCL_EXCEPT", 4), ("COM_RC_IN_MODE", 4), ("COM_OBL_RC_ACT", 0),
                        ("COM_DISARM_PRFLT", -1.0)]:
        io.set_param(name, value)


def run(a) -> dict:
    io = MavLinkIO(a.address)
    setup(io, a.flight_time)
    io.wait_ready()
    v = MavVehicle(io)
    hw = Hardware(vehicle=v, motion=MavMotion(v), battery=MavBattery(v), dock=MavDock(v), gps=MavGps(v))
    fence = (-a.fence, -a.fence, a.size + a.fence, a.size + a.fence)
    cfg = MissionConfig(height=a.height, fence=fence)
    swath = 2 * a.height * np.tan(np.radians(35)) * 0.8
    route = Lawnmower(0.0, 0.0, a.size, a.size, swath)
    energy = EnergyPolicy(flight_time=a.flight_time, cruise=a.speed)
    name = a.name or f"px4_{int(time.time())}"
    rep = Reporter(OUT / f"{name}.jsonl")
    m = Mission(hw, FusedLocalizer(), route, PlainSteer(speed=a.speed), energy, [], TrackedPad(MavPadFinder(v)), rep, cfg)
    m.lander = Lander(centred=a.centred, touch_dist=a.touch_dist, gain=a.lander_gain, face=a.face, lateral=a.lateral)   # PX4 circles the pad 0.3-0.5 m; 0.08 m never came (dev_first, 70 s in LAND)

    wall0, next_print, sample_t = time.time(), 30.0, 0.0
    failed, err, track, min_battery, max_z = None, [], [], 1.0, 0.0
    while v.t < a.minutes * 60:
        m.tick()
        p = io.local()
        lvl = hw.battery.level()
        if lvl is not None and not v.parked:             # on the dock PX4's first reading after disarm dips (3% once, 40% 0.5 s later)
            min_battery = min(min_battery, lvl)
        max_z = max(max_z, p[2])
        outside = not (fence[0] <= p[0] <= fence[2] and fence[1] <= p[1] <= fence[3])
        if outside or v.lost_offboard or m.state == "DOWN" or v.stalls > 25:
            failed = ("left fence" if outside else "left OFFBOARD " + str(v.lost_offboard[:1]) if v.lost_offboard
                      else "emergency landing" if m.state == "DOWN" else "link stalled")
            rep.log("end", t=v.t, state=m.state, why=failed)
            break
        if v.t - sample_t >= 0.5:
            sample_t = v.t
            track.append([round(v.t, 1), m.state, round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 2),
                          round(m.pose.x, 2), round(m.pose.y, 2), round(lvl, 3) if lvl is not None else None,
                          round(io.heading(), 3), round(m.pose.heading, 3)])
            if m.state in ("PATROL", "RETURN"):
                err.append(float(np.hypot(*(m.pose.xy - p[:2]))))
        if v.t >= next_print:
            next_print += 30
            print(f"  t {v.t:5.0f} s  {m.state:7s} battery {f'{lvl:.2f}' if lvl is not None else '?'}  route {route.progress:.2f}  "
                  f"at ({p[0]:5.1f}, {p[1]:5.1f}, {p[2]:4.1f})  wall {time.time() - wall0:.0f} s", flush=True)

    wall = time.time() - wall0
    out = {"name": name, "sim_s": round(v.t, 1), "wall_s": round(wall, 1), "x_realtime": round(v.t / max(wall, 1e-6), 2), "failed": failed,
           "charges": m.log.charges, "landings_missed": m.log.landings_missed, "pad_errors": v.pad_errors, "returns": m.log.returns,
           "laps": round(route.progress, 2), "battery_min": round(min_battery, 3), "max_z": round(max_z, 2),
           "est_vs_px4_median": round(float(np.median(err)), 2) if err else None, "est_vs_px4_max": round(float(np.max(err)), 2) if err else None,
           "stalls": v.stalls, "pad_search_s": round(m.log.search_s, 1), "events": m.log.events,
           "px4_text": [t for _, t in io.statustext][-40:], "state_s": {k: round(x, 1) for k, x in m.log.state_time.items()}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(out, indent=1))
    (OUT / f"{name}_track.json").write_text(json.dumps(track))
    return out


def score(test: int) -> None:
    if test not in (8, 9):
        raise SystemExit("only tests 8 and 9")
    runs = [json.loads((OUT / f"test{test}_{i}.json").read_text()) for i in range(1, 5)]
    errs = [e for r in runs for e in r["pad_errors"]]
    res = {"FLIES": all(r["failed"] is None for r in runs),
           "CYCLE": all(r["charges"] >= 3 and r["battery_min"] >= 0.05 for r in runs),
           "DOCKS": all(e < 0.5 for e in errs) and sum(r["landings_missed"] for r in runs) == 0,
           "TRACKS": all(r["est_vs_px4_max"] is not None and r["est_vs_px4_max"] <= 1.5 for r in runs),
           "per_run": [{k: r[k] for k in ("failed", "charges", "battery_min", "pad_errors", "landings_missed", "est_vs_px4_max", "laps", "state_s")} for r in runs],
           "pad_error_median": round(float(np.median(errs)), 3) if errs else None, "pad_error_max": max(errs) if errs else None}
    (OUT / f"test{test}_score.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    print(sum(res[k] for k in ("FLIES", "CYCLE", "DOCKS", "TRACKS")), "of 4")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "score":
        score(int(sys.argv[sys.argv.index("--test") + 1]))
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--address", required=True, help="pymavlink address, e.g. udpout:172.x.x.x:14580", action=_SingleValueAction)
    ap.add_argument("--minutes", type=float, default=10.0, action=_SingleValueAction)
    ap.add_argument("--size", type=float, default=20.0, action=_SingleValueAction)
    ap.add_argument("--fence", type=float, default=5.0, action=_SingleValueAction)
    ap.add_argument("--height", type=float, default=6.5, action=_SingleValueAction)
    ap.add_argument("--speed", type=float, default=1.2, action=_SingleValueAction)
    ap.add_argument("--flight-time", type=float, default=180.0, action=_SingleValueAction)
    ap.add_argument("--touch-dist", type=float, default=0.3, action=_SingleValueAction)
    ap.add_argument("--centred", type=float, default=0.6, help="m: Lander.centred (half of it below 1.2 m)", action=_SingleValueAction)
    ap.add_argument("--lander-gain", type=float, default=0.8, help="Lander.gain: forward m/s per m off the pad", action=_SingleValueAction)
    ap.add_argument("--face", type=float, default=1.0, help="Lander.face: turn to face the pad before closing in (12-10)", action=_SingleValueAction)
    ap.add_argument("--lateral", action="store_true", help="Lander slides onto the pad sideways, no turning (12-10)")
    ap.add_argument("--name", action=_SingleValueAction)
    a = ap.parse_args()
    out = run(a)
    print(json.dumps({k: v for k, v in out.items() if k not in ("events", "px4_text")}, indent=1))


if __name__ == "__main__":
    main()
