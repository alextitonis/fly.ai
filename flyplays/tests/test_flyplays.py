"""Fast checks: python -m pytest tests (needs the brain files; downloads them once)."""
import numpy as np
import pytest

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

def test_clip_frames_stay_at_50fps_whatever_the_brain_step(monkeypatch):
    # The recorder writes 50 fps, so a frame is due every 0.02 s of game time.
    # Picking every round(0.02 / dt)-th step instead makes a dt=0.04 clip play
    # at double speed (a frame every 0.04 s of game, shown for 0.02 s) and a
    # dt=0.015 clip at 0.75x. No brain needed: a fake fly and recorder.
    import flyplays.record as record_module

    frames = []

    class FakeRecorder:
        def __init__(self, out, game, fly):
            pass

        def add(self, t, state, d):
            frames.append(t)

        def close(self):
            pass

    monkeypatch.setattr(record_module, "Recorder", FakeRecorder)

    class FakeFly:
        def __init__(self, dt):
            self.dt = dt

        def configure(self, **settings):
            pass

        def reset(self, seed):
            pass

        def step(self, things):
            return Decision()

    class FakeGame(Game):
        name = "fake"

        def start(self, seed):
            pass

        def tick(self, seconds):
            return State(True, 0.0)

    play(FakeGame(), FakeFly(0.04), seed=1, seconds=0.2, clip="x.mp4")
    assert frames == pytest.approx([0.02 * i for i in range(1, 11)])

    frames.clear()
    play(FakeGame(), FakeFly(0.015), seed=1, seconds=0.15, clip="x.mp4")
    assert frames == pytest.approx([0.02 * i for i in range(1, 8)])


def test_web_route_cache_only_caches_plain_gets():
    from flyplays.games.web import WebGame

    class Response:
        def __init__(self, body):
            self.status, self.headers, self._body = 200, {}, body

        def body(self):
            return self._body

    class Request:
        def __init__(self, method, url, post_data=None, headers=None):
            self.method, self.url, self.post_data = method, url, post_data
            self.headers = headers or {}

    class Route:
        fetches = 0

        def __init__(self, request):
            self.request, self.fulfilled = request, None

        def fetch(self):
            Route.fetches += 1
            return Response(f"{self.request.method} {self.request.post_data} #{Route.fetches}".encode())

        def fulfill(self, status, headers, body):
            self.fulfilled = body

        def abort(self):
            self.fulfilled = b"aborted"

    game = WebGame()
    game.url = "https://example.com/game"
    saved = WebGame._cache
    WebGame._cache = {}
    try:
        bodies = []
        for data in ("level=1", "level=2"):
            route = Route(Request("POST", "https://example.com/api/state", data))
            game._route(route)
            bodies.append(route.fulfilled)
        assert bodies == [b"POST level=1 #1", b"POST level=2 #2"]
        for _ in range(2):
            route = Route(Request("GET", "https://example.com/app.js"))
            game._route(route)
            bodies.append(route.fulfilled)
        assert bodies[-1] == bodies[-2] == b"GET None #3"
        route = Route(Request("GET", "https://example.com/app.js", headers={"range": "bytes=0-9"}))
        game._route(route)
        assert route.fulfilled == b"GET None #4"
    finally:
        WebGame._cache = saved


def test_reused_game_keeps_its_own_brain_step(monkeypatch):
    # Game.dt is the brain step a game plays best at (Flappy 10 ms, most games
    # None = the brain's 20 ms), and play() reads it when it makes the fly.
    # The built-in games also stored the last step they were ticked with in
    # self.dt, so playing the same game object again at a different step
    # silently kept that step instead of the game's own. No brain needed.
    import flyplays.runner as runner_module
    from flyplays.games.flappy import Flappy
    from flyplays.games.web import PixelGame, WebGame

    class FakeBrain:
        dt, batch, n = 0.04, 1, 10

        def cells(self, types, side=None):
            return np.array([0])

        def reset(self, seed=None):
            pass

        def step(self, eye_drive=None, inject=()):
            return np.empty(0, np.int64)

    fruit = FruitFall()
    play(fruit, Fly(brain=FakeBrain()), seed=1, seconds=0.08)
    assert fruit.dt is None

    made = {}

    class FakeFly:
        def __init__(self, settings=None, dt=None):
            made["dt"] = dt
            self.dt = dt or 0.02

        def reset(self, seed):
            pass

        def step(self, things):
            return Decision()

    monkeypatch.setattr(runner_module, "Fly", FakeFly)
    play(fruit, None, seed=1, seconds=0.04)
    assert made["dt"] is None

    monkeypatch.setattr(WebGame, "advance", lambda self, seconds: None)
    flappy = Flappy()
    flappy.read = lambda: {"alive": True, "score": 0}
    flappy.tick(0.02)
    assert flappy.dt == 0.01 and flappy.step_dt == 0.02

    pixel = PixelGame("https://example.com/game", keys={"left": "ArrowLeft"})
    pixel.screenshot = lambda: np.zeros((8, 8, 3), np.uint8)
    pixel.t = 0.0
    pixel.tick(0.04)
    assert pixel.dt is None and pixel.step_dt == 0.04
