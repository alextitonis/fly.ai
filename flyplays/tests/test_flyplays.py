"""Fast checks: python -m pytest tests (needs the brain files; downloads them once)."""
import numpy as np

from flyplays import Decision, Fly, Thing, play
from flyplays.game import Game, State, Tap
from flyplays.games import load
from flyplays.games.fruit import FruitFall


def test_thing_at_bearings():
    t = Game.thing_at(10, 100, 5)
    assert t.bearing > 0 and abs(t.size - 2 * np.arctan(5 / np.hypot(10, 100))) < 1e-9
    assert Game.thing_at(-10, 100, 5).bearing < 0
    assert abs(Game.thing_at(0, 100, 5).bearing) < 1e-12


def test_inputs_go_to_the_side_they_are_on():
    fly = Fly(device="cpu")
    fly.inputs([Thing(bearing=-1.0, kind="target")])
    assert fly.drive["chaseL"] > 0 and fly.drive["chaseR"] == 0
    fly.inputs([Thing(bearing=1.0, kind="target")])
    assert fly.drive["chaseR"] > 0 and fly.drive["chaseL"] == 0
    fly.inputs([Thing(bearing=0.5, size=0.1, key=1)])
    fly.inputs([Thing(bearing=0.5, size=0.3, key=1)])           # it grew: looming on the right
    assert fly.drive["loomR"] > 0 and fly.drive["loomL"] == 0


def test_decision_actions():
    d = Decision(left=True, escape=True, steer_hz=(20, 5), escape_hz=(10, 100))
    assert d.actions == {"left", "escape"} and d.turn_hz == -15 and d.escape_side == "R"


def test_play_settings_do_not_leak_into_the_next_game():
    # A game's settings and a per-play override used to stay on a reused fly:
    # the next game (with no settings of its own) silently played with the
    # previous game's threshold and the one-off override. No brain needed.

    class FakeBrain:
        dt, batch, n = 0.02, 1, 10

        def cells(self, types, side=None):
            return np.array([0])

        def reset(self, seed=None):
            pass

        def step(self, eye_drive=None, inject=()):
            return np.empty(0, np.int64)

    seen = {}

    class Tuned(Game):
        name, settings = "tuned", {"threshold": 4.0}

        def start(self, seed):
            pass

        def tick(self, seconds):
            return State(True, 0.0)

    class Plain(Game):
        name, settings = "plain", {}

        def start(self, seed):
            pass

        def tick(self, seconds):
            seen["threshold"], seen["target"] = fly.p["threshold"], fly.p["target"]
            return State(True, 0.0)

    fly = Fly(brain=FakeBrain())
    play(Tuned(), fly, seconds=0.04, settings={"target": 0.25})
    assert (fly.p["threshold"], fly.p["target"]) == (6.0, 1.0)   # restored after the play
    play(Plain(), fly, seconds=0.04)
    assert seen == {"threshold": 6.0, "target": 1.0}             # defaults, not Tuned's tuning


def test_tap_rests():
    tap = Tap(0.1)
    assert tap(True, 0.02) and not tap(True, 0.02)
    for _ in range(5):
        tap(False, 0.02)
    assert tap(True, 0.02)


def test_fruit_plays_and_replays():
    fly = Fly(device="cpu")
    a = play(FruitFall(), fly, seed=7, seconds=4)
    b = play(FruitFall(), fly, seed=7, seconds=4)
    assert a.seconds > 3.9 and a.score == b.score and a.actions == b.actions


def test_load_builtin_and_path():
    assert load("fruit") is FruitFall
    assert load("flyplays.games.fruit:FruitFall") is FruitFall


def test_clip(tmp_path):
    out = tmp_path / "c.mp4"
    r = play(FruitFall(), Fly(device="cpu"), seed=1, seconds=1, clip=out)
    assert out.exists() and out.stat().st_size > 10_000 and r.clip
