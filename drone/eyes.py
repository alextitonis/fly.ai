"""From pixels to things in view: the camera pilot's whole knowledge of the world.

Takes only the four onboard camera pictures (DroneSim.eyes) and never asks the simulator where anything is. Finds:
  - a beacon of a given colour -> bearing from where it is in the picture, angular size from how many pixels it covers
  - pale upright shapes (the pillars) -> bearing and angular width from the columns they fill
and hands them over as the same Thing the exact pilot gets, so everything after this (LC10a, LPLC2, LC4, DNa02...) is
unchanged. This is a hand-written front end, like flybrain.FeatureDetectors: no learning and no ground truth. A real
camera would see noise and bad light; the sensor noise below is a start, not proof.
"""
from __future__ import annotations

import numpy as np

from sim import Thing
from sim.world import LEADER_RADIUS, PILLAR_RADIUS

ALL_CAMERAS = {"left": np.pi / 2, "front": 0.0, "right": -np.pi / 2, "back": np.pi}   # where each one looks, + = left
CAMERAS = dict(ALL_CAMERAS)   # the ones this drone has: real ones have one, maybe two
BEACON_RADIUS = 0.035        # m: the beacon's real size
COLOUR_NEAR = 0.3            # how close to the wanted colour a pixel must be
PALE = 0.3                   # pillars: at least this bright...
GREY = 0.12                  # ...with almost no colour (the sky is as bright, but blue)
MIN_PILLAR_ROWS = 0.35       # a column counts as pillar if this share of it is pale
NOISE = 2.0                  # camera noise, out of 255
SEAM = np.radians(3)         # pieces this close are one thing
SIZE_SCALE = 1.8             # the colour test misses a beacon's dim rim: checked once against the simulator on a test flight.
                             # That check ran against the old linear rad_per_px size, which understated a centred
                             # beacon by ~1.27x, so recheck this on a test flight now the geometry is exact
                             # (expect ~1.4 if the old flight was centre-dominated)


def use_cameras(names: tuple[str, ...]) -> None:
    """Fit the drone with these cameras: from then on the eyes only read these pictures."""
    CAMERAS.clear()
    CAMERAS.update({n: ALL_CAMERAS[n] for n in names})


def blobs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Runs of True in a boolean row: (start, end exclusive)."""
    d = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


class PixelEyes:
    def __init__(self, colour, width: int = 128, height: int = 96, seed: int = 0):
        self.colour = np.asarray(colour[:3], np.float32)
        self.w, self.h = width, height
        self.rng = np.random.default_rng(seed)
        # the bearing of each pixel column in its camera: a flat picture, so tan, not linear
        self.column = -np.arctan((np.arange(width) + 0.5 - width / 2) / (width / 2))   # + = left of the camera's centre
        self.rad_per_px = (np.pi / 2) / width
        # the bearing of each column's left edge, so a run of columns a..b-1 spans
        # edge[a] - edge[b] of angle. The linear rad_per_px above is only the average:
        # a centre pixel spans (2/width) rad, an edge pixel half that, so widths and
        # sizes taken from it were off by up to ~30% depending where in the picture
        # the thing sat. Sizes below use this same tan geometry as the bearings.
        self.edge = -np.arctan((np.arange(width + 1) - width / 2) / (width / 2))

    def _width(self, a: int, b: int) -> float:
        """Angular width (rad) of pixel columns a..b-1 in one camera."""
        return float(self.edge[a] - self.edge[b])

    def _local(self, xbar: float, ybar: float) -> tuple[float, float]:
        """(horizontal, vertical) rad per pixel at pixel (xbar, ybar): square pixels,
        focal length width/2 px, so each scale falls off as 1/(1+u^2) from centre."""
        u = (xbar + 0.5 - self.w / 2) / (self.w / 2)
        v = (ybar + 0.5 - self.h / 2) / (self.w / 2)
        return (2.0 / self.w) / (1.0 + u * u), (2.0 / self.w) / (1.0 + v * v)

    def things(self, pictures: dict[str, np.ndarray]) -> list[Thing]:
        # Beacon pixels per camera: (count, mean bearing, count x horizontal scale, count x mean row).
        # A beacon across a camera seam is split between two pictures; taking only the
        # camera with the most pixels (the old best-by-count) halved its apparent size
        # at the seam and put its bearing at the half's centre, so it read as suddenly
        # receding. The cameras tile the circle without overlap, so the pixels simply add.
        beacon, pillars = [], []
        for name, centre in CAMERAS.items():
            img = pictures[name].astype(np.float32)
            img += self.rng.normal(0, NOISE, img.shape)
            img = np.clip(img / 255, 0, 1)
            near = np.linalg.norm(img - self.colour, axis=2) < COLOUR_NEAR
            n = int(near.sum())
            if n:
                ys, xs = np.nonzero(near)
                bearing = centre + float(self.column[xs].mean())
                local_h, _ = self._local(float(xs.mean()), float(ys.mean()))
                beacon.append((n, bearing, n * local_h, n * float(ys.mean())))
            bright, chroma = img.mean(2), img.max(2) - img.min(2)
            pale = (bright > PALE) & (chroma < GREY)
            filled = pale.mean(0) >= MIN_PILLAR_ROWS
            for a, b in blobs(filled):
                pillars.append((_wrap(centre + float(self.column[a:b].mean())), self._width(a, b)))
        # how far is a guess from its width, knowing how wide pillars are: the same prior a fly has about its world
        out = [Thing("pillar", b, PILLAR_RADIUS * 2 / max(w_, 1e-3), w_) for b, w_ in merged(pillars)]
        if beacon:
            # Merge only contributions that sit within about a beacon width of
            # each other: the halves of a seam-split beacon are at adjacent
            # bearings, but leader-coloured pixels in a far camera are a second
            # object (or noise), and summing them in would drag the bearing and
            # inflate the size. Take the largest cluster as the leader, the
            # same proximity idea merged() applies to pillars via SEAM.
            def _diameter(c):
                _, lv = self._local(0.0, c[3] / c[0])
                return 2 * np.sqrt(c[2] * lv / np.pi)
            diam = [_diameter(c) for c in beacon]
            parent = list(range(len(beacon)))
            def _find(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i
            for i in range(len(beacon)):
                for j in range(i + 1, len(beacon)):
                    gap = abs(float(np.angle(np.exp(1j * (beacon[i][1] - beacon[j][1])))))
                    if gap <= 0.5 * (diam[i] + diam[j]) + SEAM:
                        parent[_find(i)] = _find(j)
            clusters: dict = {}
            for i, c in enumerate(beacon):
                clusters.setdefault(_find(i), []).append(c)
            beacon = max(clusters.values(), key=lambda cs: sum(c[0] for c in cs))
            n = sum(c[0] for c in beacon)
            bearing = float(np.angle(sum(c[0] * np.exp(1j * c[1]) for c in beacon)))
            _, local_v = self._local(0.0, sum(c[3] for c in beacon) / n)
            # angular diameter from the pixel count: a disc of diameter D covers
            # pi D^2 / (4 local_h local_v) pixels where it sits
            size = 2 * np.sqrt(sum(c[2] for c in beacon) * local_v / np.pi)
            # the beacon is smaller than the drone it sits on: the drone's apparent size is what the brain is told
            out.append(Thing("leader", _wrap(bearing), BEACON_RADIUS * 2 / max(size, 1e-3), size * SIZE_SCALE * LEADER_RADIUS / BEACON_RADIUS))
        return out


SATURATED, LIT = 0.7, 0.3      # a colourful thing: this saturated (the sky is less) and this bright
MIN_PIXELS = 4                 # smaller is noise
HUE_BIN = 40.0                 # degrees: pieces within this are one thing


def hue_of(rgb: np.ndarray) -> np.ndarray:
    """Hue in degrees of (..., 3) values 0..1."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return np.degrees(np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)) % 360


class ColourEyes(PixelEyes):
    """Finds colourful shapes without being told any colour: which one matters is for the brain to learn (imprint.py)."""

    def __init__(self, size_scale: float, **kw):
        super().__init__((0, 0, 0), **kw)
        self.size_scale = size_scale

    def shapes(self, pictures: dict[str, np.ndarray]) -> tuple[list[Thing], list[dict]]:
        """(pillars, colourful shapes [{hue, bearing, size, n}], the biggest piece of each colour)."""
        from scipy import ndimage
        pillars, found = [], []
        for name, centre in CAMERAS.items():
            img = np.clip((pictures[name].astype(np.float32) + self.rng.normal(0, NOISE, pictures[name].shape)) / 255, 0, 1)
            top, low = img.max(2), img.min(2)
            sat = (top - low) / np.maximum(top, 1e-3)
            labels, _ = ndimage.label((sat > SATURATED) & (top > LIT))
            for i, sl in enumerate(ndimage.find_objects(labels)):
                ys, xs = sl
                h, w_ = ys.stop - ys.start, xs.stop - xs.start
                mask = labels[sl] == i + 1
                count = int(mask.sum())
                # thin lines are the floor's grid, not things
                if count < MIN_PIXELS or max(h, w_) > 4 * min(h, w_) or count < 0.3 * h * w_:
                    continue
                hue = float(np.angle(np.exp(1j * np.radians(hue_of(img[sl][mask]))).mean(), deg=True) % 360)
                my, mx = np.nonzero(mask)
                local_h, local_v = self._local(xs.start + float(mx.mean()), ys.start + float(my.mean()))
                found.append({"hue": hue, "bearing": _wrap(centre + float(self.column[xs.start:xs.stop].mean())), "n": count,
                              "solid": count * local_h * local_v})
            filled = (img.mean(2) > PALE) & (top - low < GREY)
            for a, b in blobs(filled.mean(0) >= MIN_PILLAR_ROWS):
                pillars.append((_wrap(centre + float(self.column[a:b].mean())), self._width(a, b)))
        best: dict = {}
        for f in found:
            key = round(f["hue"] / HUE_BIN)
            if key not in best or f["n"] > best[key]["n"]:
                best[key] = f
        for f in best.values():
            f["size"] = 2 * np.sqrt(f["solid"] / np.pi) * self.size_scale
        return [Thing("pillar", b, PILLAR_RADIUS * 2 / max(w_, 1e-3), w_) for b, w_ in merged(pillars)], list(best.values())


def merged(pillars: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """A pillar across two cameras' seam comes as two pieces: one pillar, as wide as both."""
    out: list[tuple[float, float]] = []
    for b, w_ in sorted(pillars):
        if out and b - w_ / 2 - (out[-1][0] + out[-1][1] / 2) < SEAM:
            total = out[-1][1] + w_
            out[-1] = ((out[-1][0] * out[-1][1] + b * w_) / total, total)
        else:
            out.append((b, w_))
    if len(out) > 1 and (out[0][0] - out[0][1] / 2 + 2 * np.pi) - (out[-1][0] + out[-1][1] / 2) < SEAM:   # across the +-180 seam
        b0, w0 = out.pop(0)
        b1, w1 = out.pop(-1)
        total = w0 + w1
        out.append((_wrap(((b0 + 2 * np.pi) * w0 + b1 * w1) / total), total))
    return out


def _wrap(a: float) -> float:
    return float((a + np.pi) % (2 * np.pi) - np.pi)
