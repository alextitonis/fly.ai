"""A blink code for the dock light, and the reader that accepts only that code.

`beacon.py` asks for a strobe a forward camera can tell from sun glints. The sim's stand-in
(`SimBeacon`) never looks at pixels. This module is the camera side.

The code is a length-31 m-sequence (register polynomial x^5 + x^2 + 1), 0.2 s a bit, so one
cycle is 6.2 s. Mapped to +1/-1 its circular autocorrelation is 31 at the true shift and -1
at every other, which is why a steady bright spot, a short flash, or a plain on/off blink
does not pass. 0.2 s is 5 frames at 25 fps, the rate `light.py` uses for the drone's camera,
and 2 frames at 10 fps, the down camera in `run_sim.py`.

A sighting is the same pair `beacon.Sighting` carries, and the same one `fix_from` consumes:
bearing in radians, positive to the left of the nose, and depression in radians below the
horizon. The picture is read as the drone's forward camera: 90 degrees across, square pixels
(so 4:3 is 73.74 degrees down the frame, the `FOVY` in `light.py`), optical axis 30 degrees
below the horizon, as the dock light is described in `beacon.py` and `SimBeacon`. `SimBeacon`'s
own view test is a 90 by 60 degree box around that axis; the angles here are the geometric
ones, not that box.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .beacon import Beacon, Sighting


def m_sequence() -> tuple[int, ...]:
    """31 bits, 16 of them 1. Seed 11111, feedback bit0 xor bit2 (x^5 + x^2 + 1)."""
    state = 0b11111
    out = []
    for _ in range(31):
        out.append(state & 1)
        fb = (state ^ (state >> 2)) & 1
        state = (state >> 1) | (fb << 4)
    return tuple(out)


CODE: tuple[int, ...] = m_sequence()
CODE_F = np.asarray(CODE, np.float64)
BIT_S = 0.2
PERIOD = len(CODE) * BIT_S          # 6.2 s
RATES = (0.99, 1.0, 1.01)           # the lamp's clock may be 1% off, as light.py allows

# A lock has to clear all four. Set from the code's autocorrelation, not from footage:
# a random 31-bit pattern's best correlation stays under about 0.62, a square wave under
# about 0.36, and a clean lamp is above 0.94. Half a bit off the true shift the
# correlation is about 0.38, so the true shift stands away from every other by well over 0.15.
R_MIN = 0.80
MARGIN_MIN = 0.15
MOD_MIN = 40.0                      # grey levels: mean contrast on the 1-bits minus the 0-bits
ON_MIN = 50.0                       # the 1-bits themselves have to be a bright spot

CONTRAST_MIN = 40.0                 # a blob is this much brighter than the ring around it
BRIGHT_MIN = 190.0                  # and actually bright, not a dark edge
MAX_AREA = 500                      # bigger is sky, a wall, or the sun, not a lamp
K_IN = 5
K_OUT = 31                          # the ring sits outside a lamp up to about 16 px across
GATE_PX = 8.0
MAX_TRACKS = 80
MAX_BLOBS = 80
COAST_S = 1.2                       # longest run of 0s in the code is 4 bits = 0.8 s
EDGE = K_OUT // 2 + 1


def blink_on(t: float, t0: float = 0.0, rate: float = 1.0) -> bool:
    """True when the dock lamp is lit at time t. rate is the lamp clock against ours."""
    bit = int(np.floor((t - t0) * rate / BIT_S)) % len(CODE)
    return bool(CODE[bit])


@dataclass(frozen=True)
class ForwardCamera:
    """Pinhole aimed with the nose, tilted down. Pixel (u, v) is an index: 0 is the first pixel."""

    width: int = 640
    height: int = 480
    hfov: float = np.radians(90.0)
    pitch: float = np.radians(30.0)     # depression of the optical axis, radians

    @property
    def vfov(self) -> float:
        return float(2 * np.arctan(np.tan(self.hfov / 2) * self.height / self.width))

    @property
    def fx(self) -> float:
        return (self.width / 2) / np.tan(self.hfov / 2)

    @property
    def fy(self) -> float:
        return (self.height / 2) / np.tan(self.vfov / 2)

    @property
    def cx(self) -> float:
        return (self.width - 1) / 2

    @property
    def cy(self) -> float:
        return (self.height - 1) / 2


def pixel_to_angles(u: float, v: float, cam: ForwardCamera) -> tuple[float, float]:
    """(bearing, depression) of the ray through pixel (u, v). Bearing + is left."""
    xc = (u - cam.cx) / cam.fx          # right
    yc = (v - cam.cy) / cam.fy          # down the picture
    th = cam.pitch
    fwd = np.cos(th) - yc * np.sin(th)
    left = -xc
    up = -np.sin(th) - yc * np.cos(th)
    bearing = float(np.arctan2(left, fwd))
    depression = float(np.arctan2(-up, np.hypot(fwd, left)))
    return bearing, depression


def angles_to_pixel(bearing: float, depression: float, cam: ForwardCamera) -> tuple[float, float] | None:
    """Inverse of pixel_to_angles, or None if the ray is behind the camera."""
    th = cam.pitch
    fwd = np.cos(depression) * np.cos(bearing)
    left = np.cos(depression) * np.sin(bearing)
    up = -np.sin(depression)
    zc = fwd * np.cos(th) - up * np.sin(th)
    if zc <= 1e-6:
        return None
    yc = -fwd * np.sin(th) - up * np.cos(th)
    xc = -left
    u = cam.cx + (xc / zc) * cam.fx
    v = cam.cy + (yc / zc) * cam.fy
    return float(u), float(v)


def paint_lamp(frame: np.ndarray, u: float, v: float, diameter: float, value: int = 255) -> None:
    """Paint a disk of this diameter (pixels) in place. The lamp, when it is lit, is 255."""
    r = diameter / 2.0
    if r <= 0:
        return
    h, w = frame.shape[:2]
    x0 = max(0, int(np.floor(u - r)))
    x1 = min(w, int(np.ceil(u + r)) + 1)
    y0 = max(0, int(np.floor(v - r)))
    y1 = min(h, int(np.ceil(v + r)) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.ogrid[y0:y1, x0:x1]
    m = (yy - v) ** 2 + (xx - u) ** 2 <= r * r
    frame[y0:y1, x0:x1][m] = value


def _grey(frame: np.ndarray) -> np.ndarray:
    if frame.ndim == 2:
        return frame.astype(np.float32, copy=False)
    # RGB, as Camera.frame documents. Rec. 709.
    f = frame.astype(np.float32, copy=False)
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]


def _contrast(grey: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(contrast, peak). Contrast is the peak in a small window minus the ring outside it."""
    mean_in = ndimage.uniform_filter(grey, size=K_IN, mode="nearest")
    mean_out = ndimage.uniform_filter(grey, size=K_OUT, mode="nearest")
    area_in = float(K_IN * K_IN)
    area_out = float(K_OUT * K_OUT)
    annulus = (mean_out * area_out - mean_in * area_in) / (area_out - area_in)
    peak = ndimage.maximum_filter(grey, size=3, mode="nearest")
    return peak - annulus, peak


@dataclass
class _Blob:
    u: float
    v: float
    contrast: float
    area: int


def _blobs(grey: np.ndarray, contrast: np.ndarray, peak: np.ndarray) -> list[_Blob]:
    """One blob per bright peak. A flat lamp is one component; its centroid is the centre."""
    local = (grey == peak) & (contrast >= CONTRAST_MIN) & (peak >= BRIGHT_MIN)
    if EDGE > 0:
        local[:EDGE, :] = False
        local[-EDGE:, :] = False
        local[:, :EDGE] = False
        local[:, -EDGE:] = False
    if not local.any():
        return []
    labels, n = ndimage.label(local)
    ys, xs = np.nonzero(local)
    labs = labels[ys, xs]
    count = np.bincount(labs, minlength=n + 1)
    sum_u = np.bincount(labs, weights=xs.astype(np.float64), minlength=n + 1)
    sum_v = np.bincount(labs, weights=ys.astype(np.float64), minlength=n + 1)
    cmax = np.full(n + 1, -1.0, np.float64)
    np.maximum.at(cmax, labs, contrast[ys, xs])
    idx = np.flatnonzero((count[1:] >= 1) & (count[1:] <= MAX_AREA)) + 1
    if idx.size == 0:
        return []
    if idx.size > MAX_BLOBS:
        idx = idx[np.argpartition(cmax[idx], -MAX_BLOBS)[-MAX_BLOBS:]]
    return [_Blob(float(sum_u[i] / count[i]), float(sum_v[i] / count[i]), float(cmax[i]), int(count[i])) for i in idx]


def _pearson_rows(y: np.ndarray, tmpl: np.ndarray) -> np.ndarray:
    yc = y - y.mean()
    yn = np.sqrt(float((yc * yc).sum()))
    tc = tmpl - tmpl.mean(axis=1, keepdims=True)
    tn = np.sqrt((tc * tc).sum(axis=1))
    return (tc * yc).sum(axis=1) / (tn * yn + 1e-9)


def _match(ts: np.ndarray, ys: np.ndarray):
    """Best alignment of the code to this contrast trace, or None if it is too flat to score."""
    if len(ts) < 8 or float(ys.std()) < 10.0:
        return None
    dt = float(np.median(np.diff(ts))) if len(ts) > 2 else BIT_S / 5
    dt = max(dt, 1e-3)
    best = None
    for rate in RATES:
        bit = BIT_S / rate
        period = len(CODE) * bit
        nphase = int(np.ceil(period / dt))
        step = max(1, int(np.ceil(nphase / 400)))
        phases = np.arange(0, nphase, step, dtype=np.float64) * dt
        idx = np.floor((ts[None, :] - ts[0] + phases[:, None]) / bit).astype(np.int32) % len(CODE)
        tmpl = CODE_F[idx]
        r = _pearson_rows(ys, tmpl)
        k = int(np.argmax(r))
        on = tmpl[k] > 0.5
        n_on = int(on.sum())
        n_off = int((~on).sum())
        if n_on < 3 or n_off < 3:
            continue
        mod = float(ys[on].mean() - ys[~on].mean())
        on_mean = float(ys[on].mean())
        dph = np.abs(phases - phases[k])
        dph = np.minimum(dph, period - dph)
        far = dph >= (BIT_S / 2) - 1e-9
        second = float(r[far].max()) if np.any(far) else 0.0
        rec = (float(r[k]), float(r[k]) - second, mod, on_mean, on)
        if best is None or rec[0] > best[0]:
            best = rec
    return best


@dataclass(frozen=True)
class Lock:
    """One blob accepted as the dock lamp on this frame."""

    bearing: float
    depression: float
    t: float
    u: float
    v: float
    score: float
    modulation: float

    def sighting(self) -> Sighting:
        return Sighting(self.bearing, self.depression, self.t)


class _Track:
    def __init__(self, u: float, v: float, t: float):
        self.u = u
        self.v = v
        self.last_blob_t = t
        self.samples: deque = deque()
        self.accepted = False

    def trim(self, t: float) -> None:
        keep = PERIOD / min(RATES) + 0.2
        while self.samples and t - self.samples[0][0] > keep:
            self.samples.popleft()

    def velocity(self) -> tuple[float, float]:
        """px/s from the recent blob samples, over at least 0.2 s when the track has
        them, so one frame of centroid jitter does not set the speed."""
        saw = [s for s in self.samples if s[2]]
        if len(saw) < 2:
            return 0.0, 0.0
        t1, _, _, u1, v1 = saw[-1]
        base = saw[0]
        for s in reversed(saw):
            if t1 - s[0] >= 0.2:
                base = s
                break
        dt = t1 - base[0]
        if dt <= 0:
            return 0.0, 0.0
        return (u1 - base[3]) / dt, (v1 - base[4]) / dt

    def predicted(self, t: float) -> tuple[float, float]:
        """Where this spot should be at t: its last blob position carried forward at
        velocity(). A lamp in a 0-bit is dark for up to 0.8 s, and at even 10 px/s it
        is 8 px from its last blob when it lights again -- the whole gate -- so
        matching against the frozen position loses a moving lamp every long dark run."""
        vx, vy = self.velocity()
        age = t - self.last_blob_t
        return self.u + vx * age, self.v + vy * age


def _strength(tr: _Track, t: float) -> float:
    """Brightest blob this track actually saw in the coast window."""
    m = 0.0
    for s in reversed(tr.samples):
        if t - s[0] > COAST_S:
            break
        if s[2] and s[1] > m:
            m = s[1]
    return m


class BlinkReader:
    """Bright blobs, tracked, kept only when the recent contrast is the dock code.

    observe() is one frame. It returns every blob that currently passes, best score first.
    A fresh accept (a track that was not passing on the previous frame) counts in `accept_events`.
    At most `max_tracks` spots are followed. A new bright spot replaces the dimmest one, and a
    spot that has just gone dark (a lamp in a 0-bit) is kept for the coast time.
    """

    def __init__(self, camera: ForwardCamera | None = None, max_tracks: int = MAX_TRACKS):
        self.camera = camera or ForwardCamera()
        self.max_tracks = max_tracks
        self.tracks: list[_Track] = []
        self.accept_events = 0
        self.locked_frames = 0
        self.frames = 0

    def observe(self, frame: np.ndarray, t: float) -> list[Lock]:
        self.frames += 1
        cam = self.camera
        if frame.shape[0] != cam.height or frame.shape[1] != cam.width:
            raise ValueError(f"frame is {frame.shape[1]}x{frame.shape[0]}, camera is {cam.width}x{cam.height}")
        grey = _grey(frame)
        contrast, peak = _contrast(grey)
        blobs = _blobs(grey, contrast, peak)
        h, w = contrast.shape
        self.tracks = [tr for tr in self.tracks if t - tr.last_blob_t <= COAST_S]

        used: set[int] = set()
        order = sorted(range(len(self.tracks)), key=lambda i: -self.tracks[i].last_blob_t)
        for i in order:
            tr = self.tracks[i]
            pu, pv = tr.predicted(t)
            best_j, best_d = -1, GATE_PX
            for j, b in enumerate(blobs):
                if j in used:
                    continue
                d = float(np.hypot(b.u - pu, b.v - pv))
                if d < best_d:
                    best_j, best_d = j, d
            if best_j >= 0:
                b = blobs[best_j]
                used.add(best_j)
                tr.u, tr.v = b.u, b.v
                tr.last_blob_t = t
                tr.samples.append((t, b.contrast, True, b.u, b.v))
            else:
                ui = int(round(pu))
                vi = int(round(pv))
                c = float(contrast[vi, ui]) if 0 <= vi < h and 0 <= ui < w else 0.0
                tr.samples.append((t, c, False, pu, pv))
            tr.trim(t)

        fresh = [b for j, b in enumerate(blobs) if j not in used]
        fresh.sort(key=lambda b: -b.contrast)
        for b in fresh:
            if len(self.tracks) >= self.max_tracks:
                # Drop the tracked spot whose recent peaks are dimmest. A lamp in a dark bit
                # still has a bright peak in this window, so foam does not push it out.
                victim = min(self.tracks, key=lambda tr: (tr.accepted, _strength(tr, t)))
                if victim.accepted or _strength(victim, t) >= b.contrast:
                    break
                self.tracks.remove(victim)
            tr = _Track(b.u, b.v, t)
            tr.samples.append((t, b.contrast, True, b.u, b.v))
            self.tracks.append(tr)

        locks = []
        for tr in self.tracks:
            if len(tr.samples) < 8 or tr.samples[-1][0] - tr.samples[0][0] < PERIOD * 0.98:
                tr.accepted = False
                continue
            raw = list(tr.samples)
            ts = np.array([s[0] for s in raw], np.float64)
            ys = np.array([s[1] for s in raw], np.float64)
            got = _match(ts, ys)
            if got is None:
                tr.accepted = False
                continue
            score, margin, mod, on_mean, on = got
            if score < R_MIN or margin < MARGIN_MIN or mod < MOD_MIN or on_mean < ON_MIN:
                tr.accepted = False
                continue
            saw = np.array([s[2] for s in raw], bool)
            # `on` is aligned with the samples _match just scored
            if int((saw & on).sum()) < max(4, int(0.35 * int(on.sum()))):
                tr.accepted = False
                continue
            us = np.array([s[3] for s in raw], np.float64)
            vs = np.array([s[4] for s in raw], np.float64)
            # The sighting is consumed as the lamp's position at t (beacon.fix_from), so
            # report where the lamp is now, not where it was mid-window: a median over
            # the whole 6.2 s code window lags a moving lamp by about half the window
            # (37 px at 10 px/s on synthetic frames). The last three lit blobs, each
            # carried to t at the track's speed, keep a little centroid smoothing
            # without the lag -- including through a 0-bit, when the newest lit blob
            # can be 0.8 s old.
            recent = np.flatnonzero(saw & on)[-3:]
            vx, vy = tr.velocity()
            u = float(np.median(us[recent] + vx * (t - ts[recent])))
            v = float(np.median(vs[recent] + vy * (t - ts[recent])))
            bearing, depression = pixel_to_angles(u, v, cam)
            if not tr.accepted:
                self.accept_events += 1
                tr.accepted = True
            locks.append(Lock(bearing, depression, t, u, v, score, mod))
        locks.sort(key=lambda lk: -lk.score)
        if locks:
            self.locked_frames += 1
        return locks

    def push(self, frame: np.ndarray, t: float) -> Sighting | None:
        """The best sighting on this frame, or None. Same angles as beacon.Sighting."""
        locks = self.observe(frame, t)
        return locks[0].sighting() if locks else None


class BlinkBeacon(Beacon):
    """Beacon that reads frames. push() one picture, then read() returns that sighting once."""

    def __init__(self, camera: ForwardCamera | None = None):
        self.reader = BlinkReader(camera)
        self._latest: Sighting | None = None

    def push(self, frame: np.ndarray, t: float) -> Sighting | None:
        self._latest = self.reader.push(frame, t)
        return self._latest

    def read(self) -> Sighting | None:
        s, self._latest = self._latest, None
        return s
