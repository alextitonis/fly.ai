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


def test_doom_escape_on_in_between_step_still_fires():
    # dt is half a Doom tic: an escape burst on the step that does not tick
    # must survive the next decision and reach make_action
    from flyplays.games.doom import Doom

    actions = []

    class FakeGame:
        def make_action(self, action, tics):
            actions.append(list(action))

        def is_episode_finished(self):
            return False

    doom = Doom.__new__(Doom)
    doom.g, doom.can_walk, doom.clock, doom.dead = FakeGame(), True, 0.0, False
    doom.kills, doom.action, doom._pending_escape = 0, [0.0] * 4, None
    doom._read = lambda: None
    calm = Decision()
    burst = Decision(escape=True, escape_hz=(10.0, 0.0))
    doom.tick(Doom.dt); doom.act(calm)    # no tic yet
    doom.tick(Doom.dt); doom.act(burst)   # tic runs calm; burst lands between tics
    doom.tick(Doom.dt); doom.act(calm)    # no tic; used to overwrite the burst
    doom.tick(Doom.dt)                   # tic must carry the burst
    assert actions[-1][3] == 1.0
    assert actions[-1][1] == -Doom.BACK


def test_record_eyes_bar_includes_shot_drive():
    # a fireball (shot -> LPLC1) is eye drive too: the EYES bar must show it
    import types
    from collections import deque

    from flyplays.record import Recorder, font

    rec = Recorder.__new__(Recorder)
    rec.rows = np.arange(4)
    rec.raster = deque(maxlen=Recorder.COLS)
    rec.cut = (2, 4)
    rec.glow = {"left": 0, "right": 0, "escape": 0}
    rec.last_frame = None
    rec.f_mid, rec.f_small = font(40), font(30, bold=False)
    bars = {}
    rec._bar = lambda d, x, y, w, frac, col, label: bars.__setitem__(label, frac)
    rec.proc = types.SimpleNamespace(stdin=types.SimpleNamespace(write=lambda b: None))
    drive = {f"{ch}{s}": 0.0 for ch in ("chase", "loom", "threat", "shot") for s in "LR"}
    drive["shotL"] = 0.8
    fly = types.SimpleNamespace(drive=drive, L=0.0, R=0.0, fired=np.array([], int),
                                brain=types.SimpleNamespace(n=4))
    game = types.SimpleNamespace(title="t", labels={}, score_name="score",
                                 frame=lambda: np.zeros((48, 64, 3), np.uint8))
    rec.game, rec.fly = game, fly
    rec.add(0.0, types.SimpleNamespace(score=0), None)
    assert bars["left eye"] == 0.8
    assert bars["right eye"] == 0.0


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


def test_pixel_blob_keeps_its_key_while_it_moves_and_grows():
    from flyplays.games.web import PixelGame

    game = PixelGame("https://example.com/game", {"left": "ArrowLeft"},
                     player=(0.5, 0.85), facing="up")

    def mask(rects):
        m = np.zeros((100, 160), bool)
        for y0, y1, x0, x1 in rects:
            m[y0:y1, x0:x1] = True
        return m

    first = game._blobs(mask([(40, 48, 53, 58)]), "creature")
    second = game._blobs(mask([(38, 50, 57, 64)]), "creature")
    assert second[0].size > first[0].size
    assert second[0].key == first[0].key

    pair = game._blobs(mask([(20, 21, 50, 54), (23, 24, 50, 54)]), "creature")
    assert len({t.key for t in pair}) == 2

    far = game._blobs(mask([(40, 48, 130, 135)]), "creature")
    assert far[0].key not in {t.key for t in pair}


def test_moving_target_colour_is_not_also_a_creature():
    from flyplays.games.web import PixelGame

    game = PixelGame("https://example.com/game", keys={"left": "ArrowLeft"},
                     player=(0.5, 0.85), facing="up", target_color="#ff3030")
    game.prev = None
    yy, xx = np.mgrid[:480, :640]
    for cy, r in ((240, 20), (260, 28), (285, 40)):
        img = np.full((480, 640, 3), 240, np.uint8)
        img[(xx - 320) ** 2 + (yy - cy) ** 2 <= r * r] = (255, 48, 48)
        img[(xx - 500) ** 2 + (yy - cy) ** 2 <= (r // 2) ** 2] = (30, 30, 30)
        game.img = img
        things = game.sense()
        assert [t.kind for t in things].count("target") == 1
        if cy > 240:
            creatures = [t for t in things if t.kind == "creature"]
            assert creatures and all(t.bearing > 0.2 for t in creatures)


def test_pixel_players_own_sprite_is_not_a_thing():
    from flyplays.games.web import PixelGame

    def frame(discs):
        img = np.full((480, 640, 3), 240, np.uint8)
        yy, xx = np.mgrid[:480, :640]
        for cx, cy in discs:
            img[(xx - cx) ** 2 + (yy - cy) ** 2 <= 18 ** 2] = (30, 30, 30)
        return img

    game = PixelGame("https://example.com/game", {"left": "ArrowLeft"}, player=(0.5, 0.85), facing="up")
    game.prev = None
    game.img = frame([(320, 408)])
    assert game.sense() == []
    game.img = frame([(320, 392)])
    assert game.sense() == []
    game.img = frame([(320, 392), (160, 160)])
    things = game.sense()
    assert [t.kind for t in things] == ["creature"] and things[0].bearing < 0

    coloured = PixelGame("https://example.com/game", {"left": "ArrowLeft"}, player=(0.5, 0.85),
                         facing="up", target_color="#1e1e1e")
    coloured.prev = None
    coloured.img = frame([(320, 408)])
    assert coloured.sense() == []


def test_web_advance_keeps_the_fractional_millisecond():
    # The page clock takes whole milliseconds, but a brain step need not be a
    # whole number of them: rounding each step on its own ran a dt=1/60 game
    # 2% fast (17 ms a step, 1020 ms of page time per second of brain time)
    # and a dt=1/70 game 2% slow, and a sub-millisecond step never advanced
    # the page at all. The fraction carries into the next step instead, so
    # page time and brain time stay together. No browser needed.
    from flyplays.games.web import WebGame

    class FakeClock:
        def __init__(self):
            self.ms = []

        def run_for(self, ms):
            self.ms.append(ms)

    class FakePage:
        def __init__(self):
            self.clock = FakeClock()
            self.anim = []

        def evaluate(self, js, arg=None):
            self.anim.append(arg)

    for dt, steps in ((1 / 60, 60), (1 / 70, 70), (0.0004, 2500)):
        game = WebGame()
        game.page = FakePage()
        for _ in range(steps):
            game.advance(dt)
        assert abs(sum(game.page.clock.ms) - 1000) <= 1   # within the carried fraction
        assert game.page.anim == game.page.clock.ms


def test_web_route_cache_does_not_keep_an_error_response():
    # The file cache is shared by every web game in the process, so caching
    # an error poisoned it for good: one transient 503 on the warm-up load
    # was replayed on every later load and seed, and the game never loaded
    # again (a generic page still reports score = seconds survived). Only a
    # successful GET is kept; an error is fetched again next time.
    from flyplays.games.web import WebGame

    class Response:
        def __init__(self, status, body):
            self.status, self.headers, self._body = status, {}, body

        def body(self):
            return self._body

    class Request:
        method, headers = "GET", {}

        def __init__(self, url):
            self.url = url

    class Route:
        answers = [(503, b"try again"), (200, b"the game"), (200, b"newer")]

        def __init__(self, request):
            self.request, self.fulfilled = request, None

        def fetch(self):
            return Response(*Route.answers.pop(0))

        def fulfill(self, status, headers, body):
            self.fulfilled = (status, body)

        def abort(self):
            self.fulfilled = b"aborted"

    game = WebGame()
    game.url = "https://example.com/game"
    saved = WebGame._cache
    WebGame._cache = {}
    try:
        bodies = []
        for _ in range(3):
            route = Route(Request("https://example.com/app.js"))
            game._route(route)
            bodies.append(route.fulfilled)
        assert bodies == [(503, b"try again"), (200, b"the game"), (200, b"the game")]
    finally:
        WebGame._cache = saved


def test_a_game_that_fails_to_start_is_still_closed(monkeypatch):
    # A web game whose page fails to load raises out of start(), after it has
    # opened a browser context. start() used to run before the try/finally
    # that closes the game, and the clip recorder (an ffmpeg process) was
    # already running, so both leaked on exactly the failure path a flaky
    # page takes. No browser or brain needed: fakes that record closing.
    import flyplays.record as record_module

    made = []

    class FakeRecorder:
        def __init__(self, out, game, fly):
            made.append(self)

        def add(self, t, state, d):
            pass

        def close(self):
            pass

    monkeypatch.setattr(record_module, "Recorder", FakeRecorder)

    class FakeFly:
        dt = 0.02

        def configure(self, **settings):
            pass

        def reset(self, seed):
            pass

        def step(self, things):
            return Decision()

    class Boom(Game):
        name = "boom"
        closed = False

        def start(self, seed):
            raise RuntimeError("page failed to load")

        def tick(self, seconds):
            return State(True, 0.0)

        def close(self):
            Boom.closed = True

    with pytest.raises(RuntimeError, match="page failed to load"):
        play(Boom(), FakeFly(), seconds=1, clip="x.mp4")
    assert Boom.closed
    assert made == []


def test_swapped_act_does_not_rewrite_the_brains_action_counts():
    # The swapped control in examples/06 crosses left and right inside act()
    # by mutating the Decision it is handed. The counts in the Result (and
    # the clip's action glow) are the brain's, so act() gets its own copy:
    # a brain that said "left" every step must not report a right press.
    # No brain needed: a fake fly that always says left.

    class FakeFly:
        dt = 0.02

        def configure(self, **settings):
            pass

        def reset(self, seed):
            pass

        def step(self, things):
            return Decision(left=True)

    class Swapped(Game):
        name = "swapped"

        def start(self, seed):
            pass

        def tick(self, seconds):
            return State(True, 0.0)

        def act(self, d):
            d.left, d.right = d.right, d.left

    r = play(Swapped(), FakeFly(), seconds=0.06)
    assert r.actions == {"left": 1, "right": 0, "escape": 0}


def test_several_seeds_filmed_to_one_clip_name_keep_one_clip_each(monkeypatch):
    # --seed 1-3 --clip fruit.mp4 used to film every seed to the same file,
    # so only the last seed's clip survived. A clip name without {seed} now
    # gets the seed added when several seeds are played; one seed, and a
    # name that already carries {seed}, are unchanged. No brain needed.
    import types

    import flyplays.fly as fly_module
    import flyplays.runner as runner_module
    from flyplays.__main__ import run

    clips = []

    class FakeFly:
        def __init__(self, flies=1, device="auto", dt=None):
            pass

    def fake_play(game, fly, seed=1, seconds=60.0, clip=None, until=None, settings=None):
        clips.append(clip)
        return types.SimpleNamespace(clip=clip)

    monkeypatch.setattr(fly_module, "Fly", FakeFly)
    monkeypatch.setattr(runner_module, "play", fake_play)
    args = types.SimpleNamespace(flies=1, device="auto", dt=None, seed="1-3",
                                 clip="fruit.mp4", seconds=1.0, until=None, set=None)
    run(FruitFall, args)
    assert clips == ["fruit-seed1.mp4", "fruit-seed2.mp4", "fruit-seed3.mp4"]

    clips.clear()
    args.clip = "clips/fruit-{seed}.mp4"
    run(FruitFall, args)
    assert clips == ["clips/fruit-1.mp4", "clips/fruit-2.mp4", "clips/fruit-3.mp4"]

    clips.clear()
    args.seed, args.clip = "7", "fruit.mp4"
    run(FruitFall, args)
    assert clips == ["fruit.mp4"]


def test_doom_sense_bearing_kind_and_blind_spot():
    # What the fly sees in Doom: bearing + is to the player's right (Thing's
    # convention), monsters are creatures, fireballs are shots, non-monsters and
    # anything in the blind spot straight behind are not seen, and a closer
    # monster looks bigger. Only the escape latch was pinned before.
    import types

    from flyplays.games.doom import Doom

    def obj(name, x, y, i):
        return types.SimpleNamespace(name=name, position_x=x, position_y=y, id=i)

    doom = Doom.__new__(Doom)
    state = types.SimpleNamespace(
        screen_buffer=np.zeros((2, 2, 3), np.uint8),
        game_variables=[100, 0, 0, 0.0, 0.0, 0.0],   # at the origin, facing angle 0 (+x, east)
        objects=[obj("DoomImp", 0, 100, 1),           # north: to the player's left
                 obj("DoomImp", 0, -100, 2),          # south: to the right
                 obj("DoomImpBall", 100, 0, 3),       # a fireball dead ahead
                 obj("DoomImp", -100, 0, 4),          # straight behind: the blind spot
                 obj("Barrel", 50, 0, 5),             # not a monster
                 obj("DoomImp", 50, 0, 6)])           # dead ahead, closer than the fireball
    doom.g = types.SimpleNamespace(get_state=lambda: state)
    doom._read()
    seen = {t.key: t for t in doom.things}
    assert set(seen) == {1, 2, 3, 6}
    assert seen[1].kind == "creature" and abs(seen[1].bearing + np.pi / 2) < 1e-9
    assert seen[2].kind == "creature" and abs(seen[2].bearing - np.pi / 2) < 1e-9
    assert seen[3].kind == "shot" and abs(seen[3].bearing) < 1e-9
    assert seen[6].size > seen[3].size > 0

