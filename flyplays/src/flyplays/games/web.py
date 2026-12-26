"""Web games in headless Chrome, with the game's time in our hands.

Needs `pip install "flyplays[web]"` and once `flyplays install-browser` (downloads Chromium for Playwright).

How time is frozen: Playwright's fake clock replaces Date, setTimeout/setInterval, requestAnimationFrame and
performance.now, and it only moves when we tell it to; CSS animations are paused and stepped by hand by the
same amount. So the game stands still while the fly thinks, and moves exactly `dt` per brain step. Games that
keep time some other way (Web Audio clocks, workers, server-side ticks) won't freeze and aren't a fit.

Math.random is seeded, so a seed gives the same game every time. Nothing opens on screen and sound is muted.
Please only point this at games you're allowed to automate, and never at games with public leaderboards.
"""
from __future__ import annotations

import io
from urllib.parse import urlparse

import numpy as np

from ..fly import Decision
from ..game import Game, State, Tap

CHROME_ARGS = ["--mute-audio", "--autoplay-policy=user-gesture-required"]

SEED_JS = """
(() => {
  let a = %d >>> 0;
  Math.random = () => { a = (a + 0x6D2B79F5) >>> 0; let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
})();
"""

ANIM_JS = """
(dt) => {
  for (const a of document.getAnimations()) {
    if (!a.__fly) { a.__fly = 1; a.currentTime = 0; }
    a.pause();
    a.currentTime = (a.currentTime || 0) + dt;
  }
}
"""

_PW = None        # one Playwright + Chrome per process, shared by every web game
_BROWSER = None


def browser():
    global _PW, _BROWSER
    if _BROWSER is None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:
            raise SystemExit('web games need Playwright: pip install "flyplays[web]" && flyplays install-browser') from e
        _PW = sync_playwright().start()
        _BROWSER = _PW.chromium.launch(args=CHROME_ARGS)
    return _BROWSER


class WebGame(Game):
    """A game on a web page. Subclasses set `url` and `viewport`, then read the page in `read()` (return a dict)
    and say what the fly sees in `sense()`. Keys: `self.page.keyboard`."""

    url = ""
    viewport = {"width": 640, "height": 480}
    clip_box = None                 # (x, y, w, h) of the game in the page, for clips; None = the whole viewport
    same_site_only = True           # block requests to other sites (analytics, ads)
    _cache: dict = {}

    _warm: set = set()

    def start(self, seed: int) -> None:
        if self.url not in self._warm:
            # one throwaway load first, so every real game comes from the same cached files (a first load off
            # the network can play differently; after it, a seed always replays the same game)
            self._warm.add(self.url)
            self._open(seed)
            self.close()
        self._open(seed)
        self.state = self.ready(seed)

    def _open(self, seed: int) -> None:
        self.ctx = browser().new_context(viewport=self.viewport)
        self.ctx.route("**/*", self._route)
        self.page = self.ctx.new_page()
        self._ms_carry = 0.0
        self.page.add_init_script(SEED_JS % seed)
        self.page.clock.install(time=0)
        self.page.clock.pause_at(1)          # the fake clock only stands still once paused
        self.page.goto(self.url, wait_until="networkidle")
        self.page.evaluate(ANIM_JS, 0)

    def ready(self, seed: int) -> dict:
        """Called once the page has loaded: start the game (press a key, click a button...)."""
        return self.read()

    def _route(self, route):
        url = route.request.url
        if self.same_site_only and urlparse(url).netloc not in ("", urlparse(self.url).netloc):
            route.abort()
            return
        if route.request.method != "GET" or "range" in route.request.headers:
            r = route.fetch()
            route.fulfill(status=r.status, headers=r.headers, body=r.body())
            return
        if url not in self._cache:
            r = route.fetch()
            if not 200 <= r.status < 300:          # an error answer is passed on, not kept: the next load fetches again (#566)
                route.fulfill(status=r.status, headers=r.headers, body=r.body())
                return
            self._cache[url] = (r.status, r.headers, r.body())
        status, headers, body = self._cache[url]
        route.fulfill(status=status, headers=headers, body=body)

    def advance(self, seconds: float) -> None:
        total = getattr(self, "_ms_carry", 0.0) + seconds * 1000   # carry the fraction: the page moves exactly dt (#565)
        ms = int(round(total))
        self._ms_carry = total - ms
        if ms:
            self.page.clock.run_for(ms)
            self.page.evaluate(ANIM_JS, ms)

    def read(self) -> dict:
        return {}

    def tick(self, seconds: float) -> State:
        self.advance(seconds)
        self.state = self.read()
        return State(bool(self.state.get("alive", True)), float(self.state.get("score", 0)))

    def screenshot(self) -> np.ndarray:
        from PIL import Image
        kw = {}
        if self.clip_box:
            x, y, w, h = self.clip_box
            kw["clip"] = {"x": x, "y": y, "width": w, "height": h}
        return np.asarray(Image.open(io.BytesIO(self.page.screenshot(**kw))).convert("RGB"))

    def frame(self) -> np.ndarray:
        return self.screenshot()

    def close(self) -> None:
        try:
            self.ctx.unroute_all(behavior="ignoreErrors")
            self.ctx.close()
        except Exception:
            pass


class Keys:
    """Turns a Decision into key presses: "hold" keys stay down while the action is on, "tap" keys are pressed
    once and then rest. Example: Keys(page, {"left": "ArrowLeft", "right": "ArrowRight", "escape": "Space:tap"})"""

    def __init__(self, page, mapping: dict, refractory: float = 0.25):
        if not isinstance(mapping,dict) or not mapping or isinstance(refractory,bool) or np.ndim(refractory) != 0 or not np.isfinite(refractory) or refractory < 0 or any(not isinstance(a,str) or not a or not isinstance(s,str) or not s.partition(":")[0] or s.partition(":")[2] not in ("","tap","hold") for a,s in mapping.items()):
            raise ValueError(f"Keys needs a non-empty action->key[:tap|hold] mapping and a finite refractory, not {mapping!r}, {refractory!r}")
        self.page = page
        self.map = {}
        for action, spec in mapping.items():
            key, _, how = str(spec).partition(":")
            self.map[action] = (key, how or ("tap" if action == "escape" else "hold"))
        self.taps = {a: Tap(refractory) for a in self.map}
        self.down: set[str] = set()

    def __call__(self, d: Decision, dt: float) -> None:
        if isinstance(dt,bool) or np.ndim(dt) != 0 or not np.isfinite(dt) or dt < 0:
            raise ValueError(f"dt must be finite and non-negative, not {dt!r}")
        for action, (key, how) in self.map.items():
            want = getattr(d, action)
            if how == "tap":
                if self.taps[action](want, dt):
                    self.page.keyboard.press(key)
            elif want and key not in self.down:
                self.page.keyboard.down(key)
                self.down.add(key)
            elif not want and key in self.down:
                self.page.keyboard.up(key)
                self.down.discard(key)


class PixelGame(WebGame):
    """Any web game, seen only through its pixels: the fly needs no knowledge of the page.

    What the fly sees, from the screen alone:
    - anything that MOVES (frame-to-frame change, grouped into blobs) is a `creature`: it looms if it grows
      or comes closer;
    - with `target_color` set, things of that colour are `target`s to go to.
    Where the player is (`player`, as fractions of the screen) and which way it faces (`facing`: "up" for
    top-down games, "right" for side-scrollers) say what is "ahead", "left" and "right".

        PixelGame("https://example.com/game", keys={"left": "ArrowLeft", "right": "ArrowRight", "escape": "Space"},
                  player=(0.5, 0.85), facing="up", target_color="#ff3030")
    """

    name = "web"
    score_name = "seconds"

    def __init__(self, url: str, keys: dict, player=(0.5, 0.5), facing: str = "up", target_color: str | None = None,
                 start_keys: tuple = ("Space",), viewport=None, refractory: float = 0.25, grid: int = 4):
        self.url = url
        self.title = f"A REAL FLY BRAIN PLAYS {urlparse(url).netloc.upper()}"
        self.keymap = keys
        self.player = player
        self.facing = facing
        self.target = None if not target_color else np.array([int(target_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)])
        self.start_keys = start_keys
        self.refractory = refractory
        self.grid = grid
        self._blob_prev, self._blob_next = {}, 0
        if viewport:
            self.viewport = {"width": viewport[0], "height": viewport[1]}

    def ready(self, seed: int) -> dict:
        self.page.mouse.click(self.viewport["width"] / 2, self.viewport["height"] / 2)   # focus the game
        for k in self.start_keys:
            self.page.keyboard.press(k)
        self.keys = Keys(self.page, self.keymap, self.refractory)
        self.prev = None
        self._blob_prev, self._blob_next = {}, 0
        self.t = 0.0
        self.dt = 0.02
        self.img = self.screenshot()
        return {"alive": True, "score": 0}

    def tick(self, seconds: float) -> State:
        self.advance(seconds)
        self.dt = seconds
        self.t += seconds
        self.img = self.screenshot()
        return State(True, round(self.t, 1))     # a generic page can't say when you lose: score = time survived

    def _blobs(self, mask: np.ndarray, kind: str):
        from scipy import ndimage
        lab, n = ndimage.label(mask)
        g = self.grid
        H, W = mask.shape
        px, py = self.player[0] * W, self.player[1] * H
        found = []
        for sl in (ndimage.find_objects(lab) if n else []):
            ys, xs = sl
            h, w = ys.stop - ys.start, xs.stop - xs.start
            if h * w < 2:
                continue
            if xs.start <= px < xs.stop and ys.start <= py < ys.stop:
                continue                               # the player's own sprite (#563)
            cx, cy = (xs.start + xs.stop) / 2, (ys.start + ys.stop) / 2
            if self.facing == "right":                 # side view: ahead = right of the player, up = the fly's left
                dx, ahead = cy - py, cx - px
            else:                                      # top-down: ahead = up the screen
                dx, ahead = cx - px, py - cy
            if abs(np.arctan2(dx, ahead)) > np.radians(165):
                continue                               # the blind spot straight behind
            found.append((cx, cy, self.thing_at(dx * g, ahead * g, max(h, w) * g / 2, kind)))
        found = sorted(found, key=lambda f: -f[2].size)[:8]
        # a stable key: the nearest blob of the same kind in the last frame (within 12 cells), else a new one, so a
        # creature crossing a grid cell keeps its key and its growth still looms (#561)
        prev, cur, used = self._blob_prev.get(kind, []), [], set()
        for cx, cy, t in found:
            near = [((cx - a) ** 2 + (cy - b) ** 2, j) for j, (a, b, _) in enumerate(prev) if j not in used]
            d2, j = min(near, default=(1e9, -1))
            if d2 <= 12.0 ** 2:
                t.key = prev[j][2]
                used.add(j)
            else:
                t.key = (kind, self._blob_next)
                self._blob_next += 1
            cur.append((cx, cy, t.key))
        self._blob_prev[kind] = cur
        return [t for _, _, t in found]

    def sense(self):
        from scipy import ndimage
        g = self.grid
        small = self.img[: self.img.shape[0] // g * g, : self.img.shape[1] // g * g].astype(np.float32)
        small = small.reshape(small.shape[0] // g, g, small.shape[1] // g, g, 3).mean((1, 3))
        target = None if self.target is None else np.abs(small - self.target).sum(2) < 60
        things = []
        if self.prev is not None:
            moving = np.abs(small - self.prev).mean(2) > 18
            if target is not None:     # a moving target-colour thing is a target, not also a creature (+1-cell rim) (#562)
                was = np.abs(self.prev - self.target).sum(2) < 60
                moving &= ~ndimage.binary_dilation(target | was, structure=np.ones((3, 3), bool))
            things += self._blobs(moving, "creature")
        if target is not None:
            things += self._blobs(target, "target")
        self.prev = small
        return things

    def act(self, d: Decision) -> None:
        self.keys(d, self.dt)
