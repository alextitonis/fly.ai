"""A fruit fly connectome plays Freedoom.

  python doom/play.py run  --seeds 1-5 [--level center] [--mode brain|swapped|blind] [--set fire=15 ...]
  python doom/play.py clip --seed 3 [--max 25] [--out doom/videos/seed3.mp4]

Headless and silent: ViZDoom renders off-screen with sound off; nothing opens on screen.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import eye as eyemod  # noqa: E402
from fly import DEFAULT, Fly  # noqa: E402
from game import Doom  # noqa: E402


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


STEPS_PER_TIC = 2          # brain dt = 1/70 s, Doom runs 35 tics/s


def seeds(text: str) -> list[int]:
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def settings(pairs) -> dict:
    p = dict(DEFAULT)
    for kv in pairs or []:
        k, v = kv.split("=")
        if k not in p:
            raise SystemExit(f"unknown setting {k}; known: {', '.join(p)}")
        p[k] = float(v)
    return p


def play(brain, eye, seed: int, p: dict, level="center", mode="brain", recorder=None, max_seconds=60.0) -> dict:
    brain.reset(seed)
    for _ in range(35):
        brain.step()
    fly = Fly(brain, eye, dict(p), mode)
    game = Doom(level, seed)
    shots, t, alive = 0, 0.0, True
    try:
        while t < max_seconds and alive:
            for _ in range(STEPS_PER_TIC):
                fly.step(game.frame, game.things)
            a = fly.act()
            shots += a["attack"]
            alive = game.step(**a)
            t += 1 / 35
            if recorder:
                recorder.add(game, fly, a, t)
        if recorder and not alive:
            for _ in range(35):
                t += 1 / 35
                recorder.add(game, fly, {"attack": False}, t, dead=True)
    finally:
        game.close()
    return {"seed": seed, "level": level, "mode": mode, "kills": game.kills, "seconds": round(t, 1),
            "health": max(0, game.health), "shots": shots}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "clip"])
    ap.add_argument("--seeds", default="1-5", action=_SingleValueAction)
    ap.add_argument("--seed", type=int, default=1, action=_SingleValueAction)
    ap.add_argument("--level", default="center", action=_SingleValueAction)
    ap.add_argument("--mode", default="brain", action=_SingleValueAction)
    ap.add_argument("--set", nargs="*", action=_SingleValueAction)
    ap.add_argument("--flies", type=int, default=8, action=_SingleValueAction)
    ap.add_argument("--device", default="auto", action=_SingleValueAction)
    ap.add_argument("--max", type=float, default=60.0, action=_SingleValueAction)
    ap.add_argument("--out", action=_SingleValueAction)
    a = ap.parse_args()

    from flybrain import FlyBrain
    brain = FlyBrain(device=a.device, batch=a.flies, dt=1 / 70)
    eye = eyemod.load()
    p = settings(a.set)
    if a.cmd == "run":
        for sd in seeds(a.seeds):
            t0 = time.time()
            r = play(brain, eye, sd, p, a.level, a.mode, max_seconds=a.max)
            r["wall"] = round(time.time() - t0, 1)
            print(json.dumps(r), flush=True)
    else:
        from video import Recorder
        out = Path(a.out or HERE / "videos" / f"{a.level}-seed{a.seed}.mp4")
        rec = Recorder(out, brain, eye)
        r = play(brain, eye, a.seed, p, a.level, a.mode, recorder=rec, max_seconds=a.max)
        rec.close()
        print(json.dumps(r), "->", out)


if __name__ == "__main__":
    main()
