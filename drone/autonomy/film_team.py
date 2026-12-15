"""A demo film of the drone team: n drones share one forest patrol over a drone-to-drone link (run_team.run, test 7's code).

    python -m autonomy.film_team --seed 9900                        # from drone/: runs/autonomy/film/team9900.mp4 + .json
    python -m autonomy.film_team --seed 9900 --preview              # 960 x 540, quick look
    python -m autonomy.film_team --seed 9900 --down 300 600         # the link dies from 300 s to 600 s, as in test 7's DROP rule

The flight is run_team.run in team mode (plain steering, GPS on, the simulated radio link SimBus: 0.5 s delay, 10% loss,
60 m reach), the same code test 7 scored. What the film shows that is new since the single-drone film (film.py):
  - the rows are shared: each drone claims the stalest row nobody else holds, and the claim is drawn on the map in its colour
  - the rows reach the far edge of the area (#379/#380/#389), so the coverage map fills to the edge
  - every drone has its own pad on the station, kept inside the clearing (#387, #199)
  - a find by one drone is sent to the others and not reported again by them (the report log names who found it)
  - drones closer than team.APART at a similar height: the higher-numbered one holds (KEEPING APART)
  - with --down, the link drops and each drone carries on alone, then picks the shared rows back up
Looks only, as in film.py: drone 0's world is drawn, the teammates are placed in it from their own worlds every frame (the
worlds are the same seeded forest), detection is the stand-in sim_backend.SimTruthDetector, so the film says "simulation".
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import film, run_team
from .film import AMBER, FPS, KIND, MINT, RED, Director, _yaw
from .sim_backend import HERE, _footprint
from .team import APART, pad_offsets

import forest  # noqa: E402  (on the path through sim_backend)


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


COLOURS = [(72, 230, 170), (90, 170, 255), (255, 130, 205), (255, 214, 64), (190, 140, 255), (255, 150, 90)]
STATE = {"TAKEOFF": "taking off", "PATROL": "patrolling", "RETURN": "flying home", "LAND": "landing", "CHARGE": "charging",
         "EMERGENCY": "emergency", "DOWN": "down", "IDLE": "on its pad"}


class TeamDirector(Director):
    """on_tick for run_team.run: one overview camera over the whole patrol area, a HUD with every drone."""

    FAST, SLOW = 8.0, 2.0

    def __init__(self, out: Path, width: int, height: int, msaa: int, n: int, down: tuple | None, footer: str):
        super().__init__(out, width, height, msaa, after=0.0, footer=footer)
        self.n, self.down = n, down
        self.states = [None] * n
        self.cycles = [0] * n
        self.whys = [None] * n
        self.seen_n = [0] * n
        self.trails: list[list[np.ndarray]] = [[] for _ in range(n)]
        self.finder: list[int] = []          # which drone found each logged find
        self.link_state = "up"
        self.last_hold_alert = -1e9
        self.holding = [False] * n
        self.orbit = 0.0

    def _setup_team(self, world) -> None:
        self._setup(world)
        m = world.model
        self.m_mates = [m.body(f"film_mate{i}").mocapid[0] for i in range(1, self.n)]
        self.g_leds = [self.g_led] + [m.geom(f"film_led{i}").id for i in range(1, self.n)]
        self.g_halos = [m.geom(f"film_halo{i}").id for i in range(self.n)]
        self.g_beams = [m.geom(f"film_beam{i}").id for i in range(self.n)]
        self.look = None
        self.g_pad_rings = [self.g_ring] + [m.geom(f"film_pad_ring{i}").id for i in range(1, self.n)]
        self.start = forest.START.copy()

    # ---- the per-tick hook ----
    def __call__(self, fleet, t, bus) -> bool:
        w0 = fleet[0]["world"]
        if self.r is None:
            self._setup_team(w0)
        for i, d in enumerate(fleet):
            m, name = d["m"], f"DRONE {i + 1}"
            col = COLOURS[i % len(COLOURS)]
            if m.state != self.states[i]:
                if m.state == "TAKEOFF":
                    self.cycles[i] += 1
                    if self.cycles[i] == 1:
                        self._alert(f"{name} TAKES OFF", "launches are staggered, so the team is never all on the ground", col)
                    else:
                        self._alert(f"{name} BACK ON PATROL", "charged: it claims the stalest row nobody else holds", col)
                if m.state == "RETURN":
                    self.whys[i] = m.log.events[-1][3] if m.log.events else None
                    if self.whys[i] == "battery":
                        self._alert(f"{name}: BATTERY LOW", "heading home: its row is freed for the others", AMBER)
                if m.state == "CHARGE" and self.states[i] == "LAND":
                    self._alert(f"{name} DOCKED", "on its own pad of the station, charging", col)
                self.states[i] = m.state
            for s in d["rep"].scored[self.seen_n[i]:]:
                f = d["rep"].finds[s["id"] - 1]
                kcol, kname = KIND[f["kind"]]
                xy = d["world"].home + (f["x"], f["y"])
                if s["target"] is not None and s["target"] in self.shown:
                    continue
                self.shown.add(s["target"])
                self.beacons.append((xy, f["kind"], self.frames))
                st = xy - self.start
                self.log.append((t, f["kind"], st[0], st[1]))
                self.finder.append(i)
                others = ", ".join(str(j + 1) for j in range(self.n) if j != i)
                self._alert(f"{kname} SPOTTED BY DRONE {i + 1}", f"sent over the link: drone{'s' if self.n > 2 else ''} {others} won't report it again", kcol)
                self.slow_until = t + 2.5
            self.seen_n[i] = len(d["rep"].scored)
            hold = bool(d["tv"].hold)
            if hold and not self.holding[i] and t - self.last_hold_alert > 30:
                self.last_hold_alert = t
                self._alert("KEEPING APART", f"drone {i + 1} holds while a teammate at its height passes", col)
                self.slow_until = t + 2.0
            self.holding[i] = hold
        if self.down:
            now = "down" if self.down[0] <= t < self.down[1] else "up"
            if now != self.link_state:
                if now == "down":
                    self._alert("LINK DOWN", f"no messages for {(self.down[1] - self.down[0]) / 60:.0f} min: each drone keeps patrolling on its own", RED)
                else:
                    self._alert("LINK BACK", "row claims and finds flow again", MINT)
                self.slow_until = t + 2.5
                self.link_state = now
        speed = self.SLOW if t < self.slow_until else self.FAST
        while self.next <= t:
            self._team_frame(fleet, t, bus, speed)
            self.next += speed / FPS
        return False

    # ---- one frame ----
    def _team_props(self, fleet) -> None:
        w0 = fleet[0]["world"]
        d0 = w0.data
        self._place_props(w0, fleet[0]["m"], fleet[0]["v"])        # people, animals, find pillars, strobe, drone 0's LED and pad ring
        for j, mid in enumerate(self.m_mates, start=1):
            w = fleet[j]["world"]
            d0.mocap_pos[mid] = w.pos
            d0.mocap_quat[mid] = _yaw(float(w.heading))
        pulse = 0.5 + 0.5 * np.sin(self.frames / 6)
        for i, d in enumerate(fleet):
            c = np.array(COLOURS[i % len(COLOURS)]) / 255
            st = d["m"].state
            led = np.array(AMBER) / 255 if st in ("RETURN", "LAND") else np.array(RED) / 255 if st in ("EMERGENCY", "DOWN") else c
            w0.model.geom_rgba[self.g_leds[i]] = [*led, 1.0]
            air = st not in ("CHARGE", "IDLE")
            w0.model.geom_rgba[self.g_halos[i]] = [*c, 0.95 if air else 0.0]
            w0.model.geom_rgba[self.g_beams[i]] = [*c, 0.35 if air and d["world"].pos[2] > 2 else 0.0]
            ring = c * (0.35 + 0.65 * pulse) if st == "CHARGE" else np.array([0.85, 0.87, 0.9])
            w0.model.geom_rgba[self.g_pad_rings[i]] = [*ring, 1.0]

    def _overview(self, fleet) -> None:
        """Over the area, drawn toward the drones in the air so they stay big enough to read."""
        w0 = fleet[0]["world"]
        centre = self.start + self.area / 2
        air = [d["world"].pos[:2] for d in fleet if d["m"].state not in ("CHARGE", "IDLE")]
        want = 0.4 * centre + 0.6 * np.mean(air, axis=0) if air else centre
        self.look = want if self.look is None else self.look + 0.03 * (want - self.look)
        self.cam.lookat[:] = np.r_[self.look, 3.0]
        self.cam.distance = 1.1 * self.area
        self.cam.elevation = -54.0
        self.cam.azimuth = 215.0 + 2.0 * self.frames / FPS
        self.r.update_scene(w0.data, self.cam, scene_option=self.opt)

    def _team_frame(self, fleet, t, bus, speed) -> None:
        w0 = fleet[0]["world"]
        self._team_props(fleet)
        self._overview(fleet)
        rgb = self.r.render()
        n = self.cov.shape[0]
        c = (np.arange(n) + 0.5) / n * 2 * (self.half + 1) - (self.half + 1)
        gx, gy = np.meshgrid(c, c, indexing="ij")
        for i, d in enumerate(fleet):
            p = d["world"].pos
            tr = self.trails[i]
            if d["m"].state != "CHARGE" and (not tr or np.hypot(*(p[:2] - tr[-1])) > 0.3):
                tr.append(p[:2].copy())
            if p[2] > 3 and d["m"].state in ("PATROL", "RETURN"):
                self.cov |= np.hypot(gx - p[0], gy - p[1]) < _footprint(p, d["hw"].down_camera)
        im = Image.fromarray(rgb).convert("RGBA")
        hud = Image.new("RGBA", im.size, (0, 0, 0, 0))
        self._team_hud(ImageDraw.Draw(hud), hud, fleet, t, bus, speed)
        self.ff.stdin.write(np.asarray(Image.alpha_composite(im, hud).convert("RGB")).tobytes())
        self.frames += 1

    # ---- the HUD ----
    def _team_hud(self, d: ImageDraw.ImageDraw, hud: Image.Image, fleet, t, bus, speed) -> None:
        k, W, H = self.k, self.W, self.H
        pad = int(32 * k)
        # top left: the team, one line a drone
        bw, lh = int(640 * k), int(38 * k)
        bh = int(96 * k) + lh * self.n
        d.rounded_rectangle([pad, pad, pad + bw, pad + bh], radius=int(16 * k), fill=(0, 0, 0, 165))
        d.text((pad + int(24 * k), pad + int(12 * k)), f"{self.n} DRONES, ONE FOREST", font=self.f_big, fill=(255, 255, 255, 255))
        for i, dr in enumerate(fleet):
            col = COLOURS[i % len(COLOURS)]
            y = pad + int(80 * k) + i * lh
            d.ellipse([pad + int(26 * k), y + int(8 * k), pad + int(44 * k), y + int(26 * k)], fill=(*col, 255))
            st = dr["m"].state
            what = STATE.get(st, st.lower())
            route = dr["route"]
            if st == "PATROL" and getattr(route, "row", None) is not None:
                what += f"  ·  row {route.row + 1} of {len(route.rows)}"
            if self.holding[i]:
                what += "  ·  holding"
            lvl = dr["hw"].battery.level()
            d.text((pad + int(56 * k), y), f"drone {i + 1}   {what}", font=self.f_small, fill=(235, 238, 236, 255))
            bx = pad + bw - int(150 * k)
            bc = MINT if lvl is not None and lvl > 0.3 else AMBER if lvl is not None and lvl > 0.15 else RED
            d.rounded_rectangle([bx, y + int(6 * k), bx + int(80 * k), y + int(28 * k)], radius=int(4 * k), outline=(255, 255, 255, 180), width=max(1, int(2 * k)))
            d.rounded_rectangle([bx + int(2 * k), y + int(8 * k), bx + int(2 * k) + int(76 * k * max(0.02, lvl or 0.0)), y + int(26 * k)], radius=int(3 * k), fill=(*bc, 255))
            d.text((bx + int(90 * k), y), f"{(lvl or 0) * 100:3.0f}%" if lvl is not None else "?", font=self.f_small, fill=(255, 255, 255, 255))
        # top right: the map
        S = self.map_bg.size[0]
        mx, my = W - pad - S, pad
        hud.alpha_composite(self.map_bg, (mx, my))
        n = self.cov.shape[0]
        cov = np.zeros((n, n, 4), np.uint8)
        cov[self.cov.T[::-1]] = (MINT[0], MINT[1], MINT[2], 60)
        hud.alpha_composite(Image.fromarray(cov).resize((S, S), Image.NEAREST), (mx, my))
        route0 = fleet[0]["route"]
        x0, x1 = self.start[0] + route0.x0, self.start[0] + route0.x1
        owner = {dr["route"].row: i for i, dr in enumerate(fleet) if dr["m"].state == "PATROL" and getattr(dr["route"], "row", None) is not None}
        for r, ry in enumerate(route0.rows):          # the shared rows, the claimed ones in their drone's colour
            y = self.start[1] + ry
            a, b = np.add(self._map(x0, y, S), (mx, my)), np.add(self._map(x1, y, S), (mx, my))
            if r in owner:
                d.line([tuple(a), tuple(b)], fill=(*COLOURS[owner[r] % len(COLOURS)], 200), width=max(2, int(4 * k)))
            else:
                d.line([tuple(a), tuple(b)], fill=(255, 255, 255, 45), width=max(1, int(1 * k)))
        for i, tr in enumerate(self.trails):
            if len(tr) > 1:
                pts = [tuple(np.add(self._map(x, y, S), (mx, my))) for x, y in tr[-400:]]
                d.line(pts, fill=(*COLOURS[i % len(COLOURS)], 150), width=max(1, int(2 * k)))
        for i, dr in enumerate(fleet):                # pads
            hx, hy = np.add(self._map(*dr["world"].home, S), (mx, my))
            r = int(7 * k)
            d.rectangle([hx - r, hy - r, hx + r, hy + r], fill=(240, 240, 240, 255), outline=(*COLOURS[i % len(COLOURS)], 255), width=max(1, int(2 * k)))
        for xy, kind, _ in self.beacons:
            u, w_ = np.add(self._map(*xy, S), (mx, my))
            r = int(8 * k)
            d.ellipse([u - r, w_ - r, u + r, w_ + r], fill=(*KIND[kind][0], 255), outline=(0, 0, 0, 255), width=max(1, int(2 * k)))
        for i, dr in enumerate(fleet):                # drones
            if dr["m"].state == "CHARGE":
                continue
            u, w_ = np.add(self._map(*dr["world"].pos[:2], S), (mx, my))
            h = dr["world"].heading
            tri = [(u + 14 * k * np.cos(h), w_ - 14 * k * np.sin(h)), (u + 9 * k * np.cos(h + 2.5), w_ - 9 * k * np.sin(h + 2.5)),
                   (u + 9 * k * np.cos(h - 2.5), w_ - 9 * k * np.sin(h - 2.5))]
            d.polygon(tri, fill=(*COLOURS[i % len(COLOURS)], 255), outline=(0, 0, 0, 255))
        d.text((mx + int(14 * k), my + S + int(6 * k)), "shaded: watched  ·  coloured row: whose row", font=self.f_tiny, fill=(225, 230, 228, 230))
        d.text((mx + int(14 * k), my + S + int(30 * k)), "squares: each drone's own pad", font=self.f_tiny, fill=(225, 230, 228, 230))
        # bottom left: the link and the clock
        by = H - pad - int(150 * k)
        d.rounded_rectangle([pad, by, pad + int(560 * k), H - pad], radius=int(16 * k), fill=(0, 0, 0, 165))
        down = self.link_state == "down"
        lost = 100.0 * bus.lost / max(bus.sent, 1) if bus is not None else 0.0
        d.text((pad + int(24 * k), by + int(14 * k)), "LINK DOWN" if down else "LINK", font=self.f_mid, fill=(*(RED if down else MINT), 255))
        d.text((pad + int(24 * k), by + int(56 * k)),
               "nothing gets through: each flies its own rows" if down else "position, rows and finds, twice a second",
               font=self.f_small, fill=(215, 220, 218, 255))
        mm, ss = divmod(int(t), 60)
        d.text((pad + int(24 * k), by + int(94 * k)), f"mission time {mm:02d}:{ss:02d}   » {speed:g}x   ·   {bus.sent if bus else 0} messages, {lost:.0f}% lost",
               font=self.f_tiny, fill=(200, 206, 203, 255))
        # bottom right: the report log, with who found it
        lines = list(zip(self.log, self.finder))[-4:]
        lw = int(520 * k)
        lh2 = int(46 * k) + int(32 * k) * max(1, len(lines))
        lx, ly = W - pad - lw, H - pad - lh2
        d.rounded_rectangle([lx, ly, W - pad, H - pad], radius=int(16 * k), fill=(0, 0, 0, 165))
        d.text((lx + int(22 * k), ly + int(10 * k)), "REPORTS  (shared, each once)", font=self.f_tiny, fill=(170, 178, 174, 255))
        if not lines:
            d.text((lx + int(22 * k), ly + int(40 * k)), "nothing yet", font=self.f_small, fill=(150, 156, 152, 255))
        for i, ((tt, kind, x, y), who) in enumerate(lines):
            mm, ss = divmod(int(tt), 60)
            yy = ly + int(40 * k) + i * int(32 * k)
            d.ellipse([lx + int(22 * k), yy + int(8 * k), lx + int(36 * k), yy + int(22 * k)], fill=(*KIND[kind][0], 255))
            d.text((lx + int(48 * k), yy), f"{mm:02d}:{ss:02d}  {kind:<7s} by drone {who + 1}", font=self.f_small, fill=(235, 238, 236, 255))
            d.ellipse([lx + lw - int(40 * k), yy + int(8 * k), lx + lw - int(26 * k), yy + int(22 * k)], fill=(*COLOURS[who % len(COLOURS)], 255))
        d.text((pad, H - pad - int(184 * k)), self.footer, font=self.f_tiny, fill=(235, 238, 236, 210))
        live = [a for a in self.alerts if self.frames - a[0] < 2.5 * FPS]
        if live:
            f0, text, sub, colour = live[-1]
            age = (self.frames - f0) / FPS
            alpha = min(1.0, age / 0.2, (2.5 - age) / 0.4)
            tw, sw = d.textlength(text, font=self.f_big), d.textlength(sub, font=self.f_small)
            bw2 = int(max(tw, sw) + 70 * k)
            x0, y0 = (W - bw2) // 2, int(H * 0.34)
            d.rounded_rectangle([x0, y0, x0 + bw2, y0 + int(112 * k)], radius=int(18 * k), fill=(0, 0, 0, int(185 * alpha)), outline=(*colour, int(255 * alpha)), width=max(2, int(3 * k)))
            d.text(((W - tw) // 2, y0 + int(10 * k)), text, font=self.f_big, fill=(*colour, int(255 * alpha)))
            d.text(((W - sw) // 2, y0 + int(70 * k)), sub, font=self.f_small, fill=(230, 233, 231, int(255 * alpha)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=9900, action=_SingleValueAction)
    ap.add_argument("--drones", type=int, default=3, action=_SingleValueAction)
    ap.add_argument("--minutes", type=float, default=15.0, help="sim minutes (test 7 ran 15)", action=_SingleValueAction)
    ap.add_argument("--down", type=float, nargs=2, default=None, help="link dead from..to (s), as test 7's down runs (300 600)", action=_SingleValueAction)
    ap.add_argument("--preview", action="store_true", help="960 x 540, no smoothing: a quick look")
    ap.add_argument("--out", default=None, action=_SingleValueAction)
    a = ap.parse_args()
    offsets = pad_offsets(a.drones)
    film.TEAM = {"mates": a.drones - 1, "offsets": offsets}
    run_args = argparse.Namespace(seed=a.seed, mode="team", link="sim", drones=a.drones, minutes=a.minutes, down=a.down, height=6.5, speed=1.2,
                                  size=28.0, fence=8.0, flight_time=240.0, charge_time=120.0, name=f"film{a.seed}", film=True)
    tag = "_down" if a.down else ""
    out = Path(a.out) if a.out else HERE / "runs" / "autonomy" / "film" / f"team{a.seed}_{a.drones}d{tag}{'_preview' if a.preview else ''}.mp4"
    W, H = (960, 540) if a.preview else (1920, 1080)
    footer = f"simulation  ·  {a.drones} drones  ·  no pilot  ·  a simulated drone-to-drone radio link (0.5 s delay, 10% loss)  ·  GPS receive-only"
    d = TeamDirector(out, W, H, msaa=1 if a.preview else 8, n=a.drones, down=tuple(a.down) if a.down else None, footer=footer)
    d.area = run_args.size
    d.card([(f"{'Three' if a.drones == 3 else a.drones} drones. One forest. No pilot.", "big"),
            ("They split the patrol row by row and share what they find,", "small"),
            ("keep apart in the air, and take turns on their own pads to charge.", "small"),
            *([("Halfway through, the link between them goes down.", "small")] if a.down else [])], 4.5)
    res = run_team.run(run_args, on_tick=d)
    fails = res.get("failed") or []
    d.card([("Team patrol", "mid"),
            (f"found {res['found_n']} of {res['targets']}: the fire, the people, the animals, each reported once", "small"),
            (f"every drone charged {min(res['charges'])}-{max(res['charges'])} times  ·  closest two came {res['min_sep']} m", "small"),
            ("no failures" if not fails else f"failed: {fails}", "small"),
            ("simulation", "small")], 4.5)
    d.close()
    res["film"], res["film_frames"] = str(out), d.frames
    out.with_suffix(".json").write_text(json.dumps({k: v for k, v in res.items() if k != "events"}, indent=1, default=str))
    print(json.dumps({k: res.get(k) for k in ("seed", "sim_s", "wall_s", "failed", "charges", "found", "found_n", "targets", "min_sep", "holds", "link_sent", "link_lost", "film_frames")}, default=str))


if __name__ == "__main__":
    main()
