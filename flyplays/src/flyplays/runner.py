"""Play one game with one fly brain."""
from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from .fly import Fly
from .game import Game, State


@dataclass
class Result:
    game: str
    seed: int
    score: float
    seconds: float
    alive: bool
    actions: dict = field(default_factory=dict)
    wall: float = 0.0
    clip: str | None = None

    def __str__(self) -> str:
        acts = ", ".join(f"{k} {v}" for k, v in self.actions.items())
        end = "still going" if self.alive else "game over"
        return f"{self.game} seed {self.seed}: score {self.score:g} in {self.seconds:.1f} s ({end}; {acts})"


def play(game: Game, fly: Fly | None = None, seed: int = 1, seconds: float = 60.0, clip: str | Path | None = None,
         until: float | None = None, settings: dict | None = None, quiet: bool = True) -> Result:
    """Play `game` until it ends, `seconds` of game time pass, or the score reaches `until`.

    fly:      a Fly (made for you when left out, with the game's own interface settings)
    clip:     path of an .mp4 to film (9:16, the game on top and the fly's neurons underneath)
    settings: interface settings to override for this play only (see flyplays.fly.DEFAULT)

    The game's settings and any override apply to this play only: a reused fly gets its previous settings back
    afterwards, so one game's tuning (or a one-off override) doesn't leak into the next game it plays (from #487).
    """
    if isinstance(seed, bool) or not isinstance(seed, int) \
            or not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not 0 <= seconds < float("inf") \
            or (until is not None and (not isinstance(until, (int, float)) or isinstance(until, bool)
                                       or until != until or abs(until) == float("inf"))) \
            or (settings is not None and not isinstance(settings, dict)) \
            or (clip is not None and not isinstance(clip, (str, Path))) or not isinstance(quiet, bool):
        raise ValueError(f"malformed play arguments: seed={seed!r} seconds={seconds!r} until={until!r}")
    saved = dict(fly.p) if getattr(fly, "p", None) is not None else None
    try:
        return _play(game, fly, seed, seconds, clip, until, settings, quiet)
    finally:
        if saved is not None:
            fly.p = saved


def _play(game: Game, fly: Fly | None, seed: int, seconds: float, clip: str | Path | None,
          until: float | None, settings: dict | None, quiet: bool) -> Result:
    t0 = time.time()
    if fly is None:
        fly = Fly(settings={**game.settings, **(settings or {})}, dt=game.dt)
    else:
        fly.configure(**{**game.settings, **(settings or {})})
    fly.reset(seed)
    rec = None
    next_frame = 0.02      # clips stay at 50 fps whatever the brain step: a frame every 0.02 s of game time
    counts = {"left": 0, "right": 0, "escape": 0}
    was = set()
    t, n, state, stop_at = 0.0, 0, State(), None
    try:
        game.start(seed)
        if clip:
            from .record import Recorder
            rec = Recorder(clip, game, fly)
        while t < seconds:
            state = game.tick(fly.dt)
            t += fly.dt
            n += 1
            if not state.alive:
                break
            d = fly.step(game.sense())
            game.act(replace(d))
            now = d.actions
            for a in now - was:                     # count each new press, not every step it's held
                counts[a] += 1
            was = now
            if rec:
                while next_frame <= t + 1e-9:      # a step longer than a frame holds the frame, a shorter one waits
                    rec.add(next_frame, state, d)
                    next_frame += 0.02
            if not quiet and n % int(round(1 / fly.dt)) == 0:
                print(f"  {t:5.1f}s  {game.score_name} {state.score:g}", flush=True)
            if until is not None and state.score >= until and stop_at is None:
                stop_at = t + 0.8                   # a moment after the goal, for the clip
            if stop_at is not None and t >= stop_at:
                break
        if rec and not state.alive:                 # a second of the ending
            for _ in range(50):
                game.tick(0.02)
                t += 0.02
                rec.add(t, state, None)
    finally:
        game.close()
        if rec:
            rec.close()
    return Result(game.name, seed, float(state.score), round(t, 2), bool(state.alive), counts,
                  round(time.time() - t0, 1), str(clip) if clip else None)
