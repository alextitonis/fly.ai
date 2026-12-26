"""flyplays command line.

    flyplays list
    flyplays play fruit [--seed 3] [--seconds 60] [--clip fruit.mp4]
    flyplays play flappy --flies 8 --dt 0.01 --clip flappy.mp4
    flyplays play doom --opt level=e1m1
    flyplays play my_game:MyGame                      # your own game class
    flyplays web https://example.com/game --keys left=ArrowLeft,right=ArrowRight,escape=Space \\
                 --player 0.5,0.85 --facing up [--target-color "#ff3030"] [--clip web.mp4]
    flyplays install-browser                          # once, for web games
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path
import sys


def seeds(text: str) -> list[int]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"seeds must be a non-empty string like '1-5', not {text!r}")
    out = []
    for part in text.split(","):
        a, sep, b = part.strip().partition("-")
        try:
            lo, hi = int(a), int(b) if sep else int(a)
        except ValueError:
            raise ValueError(f"malformed seed range {part!r} in {text!r}") from None
        if lo < 0 or hi < lo or hi - lo > 10000:
            raise ValueError(f"seed range must ascend from a non-negative seed, not {part!r}")
        out += list(range(lo, hi + 1))
    return out


def pairs(items, cast=float) -> dict:
    if items is not None and (not isinstance(items, (list, tuple)) or any(not isinstance(kv, str) for kv in items)):
        raise ValueError(f"pairs must be a list of 'key=value' strings, not {items!r}")
    if cast is not None and not callable(cast):
        raise ValueError(f"cast must be callable or None, not {cast!r}")
    out = {}
    for kv in items or []:
        for one in kv.split(","):
            k, sep, v = one.partition("=")
            if not sep or not k.strip() or not v.strip():
                raise ValueError(f"malformed key=value pair {one!r}")
            try:
                casted = cast(v) if cast else v
            except (ValueError, TypeError):
                raise ValueError(f"malformed value in pair {one!r}") from None
            if isinstance(casted, float) and (casted != casted or abs(casted) == float("inf")):
                raise ValueError(f"value in pair {one!r} must be finite")
            out[k.strip()] = casted
    return out


def value(v: str):
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"value must be a non-empty string, not {v!r}")
    for f in (int, float):
        try:
            parsed = f(v)
        except ValueError:
            continue
        if isinstance(parsed, float) and (parsed != parsed or abs(parsed) == float("inf")):
            raise ValueError(f"value must be finite, not {v!r}")
        return parsed
    return {"true": True, "false": False}.get(v.lower(), v)


def common(ap):
    ap.add_argument("--seed", default="1", help="a seed, or a range like 1-10")
    ap.add_argument("--seconds", type=float, default=60.0, help="stop after this much game time")
    ap.add_argument("--until", type=float, help="stop shortly after reaching this score")
    ap.add_argument("--clip", help="film to this .mp4 (9:16); with several seeds, {seed} is replaced")
    ap.add_argument("--flies", type=int, default=1, help="flies voting (a brain batch; best on a GPU)")
    ap.add_argument("--device", default="auto", help="auto | cpu | cuda")
    ap.add_argument("--dt", type=float, help="brain step in seconds (default 0.02)")
    ap.add_argument("--set", nargs="*", help="interface settings, e.g. threshold=8 escape=60 (see flyplays.fly.DEFAULT)")


def run(game_factory, a, game_dt=None) -> None:
    from .fly import Fly
    from .runner import play
    fly = Fly(flies=a.flies, device=a.device, dt=a.dt or game_dt)
    seed_list = seeds(a.seed)
    for sd in seed_list:
        clip = a.clip.replace("{seed}", str(sd)) if a.clip else None
        if clip and len(seed_list) > 1 and "{seed}" not in a.clip:   # several seeds, one name: one clip each, not overwritten (#568)
            path = Path(clip)
            clip = str(path.with_name(f"{path.stem}-seed{sd}{path.suffix}"))
        r = play(game_factory(), fly, seed=sd, seconds=a.seconds, clip=clip, until=a.until, settings=pairs(a.set))
        print(r, f"-> {r.clip}" if r.clip else "", flush=True)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="flyplays", description="A real fruit fly brain plays games.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="the built-in games")
    p = sub.add_parser("play", help="play a built-in game or your own (module:Class)")
    p.add_argument("game")
    p.add_argument("--opt", nargs="*", help="game options, e.g. level=e1m1 easy=true")
    common(p)
    w = sub.add_parser("web", help="play any web game, seen through its pixels")
    w.add_argument("url")
    w.add_argument("--keys", required=True, help="action=key pairs: left=ArrowLeft,right=ArrowRight,escape=Space "
                                                 "(add :tap or :hold; escape taps, left/right hold by default)")
    w.add_argument("--player", default="0.5,0.5", help="where the player is, as x,y fractions of the screen")
    w.add_argument("--facing", default="up", choices=["up", "right"], help="up = top-down, right = side-scroller")
    w.add_argument("--target-color", help="colour of things to go to, e.g. #ff3030")
    w.add_argument("--start-keys", default="Space", help="keys pressed once to start the game (comma-separated)")
    w.add_argument("--size", default="640,480", help="browser window, width,height")
    common(w)
    sub.add_parser("install-browser", help="download Chromium for web games (once)")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        from .games import GAMES
        for name, (_, about) in GAMES.items():
            print(f"  {name:8} {about}")
        print("  web      any web game by URL: flyplays web <url> --keys ...")
    elif a.cmd == "install-browser":
        sys.exit(subprocess.call([sys.executable, "-m", "playwright", "install", "chromium"]))
    elif a.cmd == "play":
        from .games import load
        cls = load(a.game)
        opts = {k: value(v) for k, v in pairs(a.opt, cast=None).items()}
        run(lambda: cls(**opts), a, getattr(cls, "dt", None))
    elif a.cmd == "web":
        from .games.web import PixelGame
        px, py = (float(x) for x in a.player.split(","))
        size = tuple(int(x) for x in a.size.split(","))
        keys = pairs([a.keys], cast=None)
        run(lambda: PixelGame(a.url, keys, (px, py), a.facing, a.target_color,
                              tuple(k for k in a.start_keys.split(",") if k), size), a)


if __name__ == "__main__":
    main()
