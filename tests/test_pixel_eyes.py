"""Regression tests: PixelEyes angular sizes use the cameras' tan geometry, and a
beacon split across a camera seam is one beacon, not the bigger half of one.

drone/eyes.py imports the simulator at module level, so this pulls the classes
out of the source instead of importing it (as test_choose_hue_wrap.py does).
"""
from __future__ import annotations

import ast
from collections import namedtuple
from pathlib import Path

import numpy as np

_source = (Path(__file__).resolve().parent.parent / "drone" / "eyes.py").read_text()
_tree = ast.parse(_source)
_wanted = {"PixelEyes", "blobs", "merged", "_wrap"}
_nodes = [n for n in _tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in _wanted]
Thing = namedtuple("Thing", ["kind", "bearing", "distance", "size"])
_ns = {
    "np": np,
    "Thing": Thing,
    "CAMERAS": {"left": np.pi / 2, "front": 0.0, "right": -np.pi / 2, "back": np.pi},
    "BEACON_RADIUS": 0.035,
    "COLOUR_NEAR": 0.3,
    "PALE": 0.3,
    "GREY": 0.12,
    "MIN_PILLAR_ROWS": 0.35,
    "NOISE": 0.0,
    "SEAM": np.radians(3),
    "SIZE_SCALE": 1.8,
    "LEADER_RADIUS": 0.08,
    "PILLAR_RADIUS": 0.12,
}
exec(compile(ast.Module(body=_nodes, type_ignores=[]), "eyes", "exec"), _ns)
PixelEyes = _ns["PixelEyes"]

W, H = 128, 96
BEACON = (51, 255, 153)      # sim.world BEACONS["leader"] x 255
PALE_PX = (220, 220, 220)


def _pictures():
    return {name: np.zeros((H, W, 3), np.uint8) for name in ("front", "left", "back", "right")}


def _disc(img, xc, yc, r_h, r_v, rgb):
    ys, xs = np.mgrid[0:H, 0:W]
    m = ((xs + 0.5 - xc) / r_h) ** 2 + ((ys + 0.5 - yc) / r_v) ** 2 < 1
    img[m] = rgb


def _leader(pics):
    eyes = PixelEyes((0.2, 1.0, 0.6), seed=0)
    return next(t for t in eyes.things(pics) if t.kind == "leader")


def test_beacon_across_a_camera_seam_is_one_beacon():
    # A 1 m beacon at bearing +45 deg sits on the front/left seam: half its
    # pixels in each picture (ellipse radii from the tan geometry at 1 m).
    pics = _pictures()
    _disc(pics["front"], 0.0, H / 2, 4.5, 2.3, BEACON)
    _disc(pics["left"], float(W), H / 2, 4.5, 2.3, BEACON)
    t = _leader(pics)
    assert abs(np.degrees(t.bearing) - 45.0) < 1.5
    # Taking only the fuller camera read this as ~1.30 m (and 0.93 m just
    # before the seam): the apparent size dipped as it crossed.
    assert 0.85 < t.distance < 1.15


def test_centred_pillar_distance_uses_the_tan_width():
    pics = _pictures()
    pics["front"][:, 60:68] = PALE_PX
    eyes = PixelEyes((0.2, 1.0, 0.6), seed=0)
    (t,) = [t for t in eyes.things(pics) if t.kind == "pillar"]
    # Columns 60..67 span theta(60)-theta(68) = 7.15 deg, not 8 x 0.703 deg:
    # distance 0.24 / 0.1249 rad = 1.92 m. The linear scale said 2.44 m.
    assert abs(t.distance - 1.92) < 0.05
    assert abs(np.degrees(t.bearing)) < 1.0


def test_single_camera_beacon_bearing_and_distance():
    pics = _pictures()
    _disc(pics["front"], W / 2, H / 2, 3.0, 3.0, BEACON)
    t = _leader(pics)
    assert abs(np.degrees(t.bearing)) < 0.5
    # 6 px across at the centre scale 2/128 rad/px: D = 0.0938 rad, d = 0.75 m.
    assert 0.68 < t.distance < 0.82

def test_beacon_colour_in_the_opposite_camera_is_not_merged():
    # Leader in front, a smaller leader-coloured disc behind: the stray
    # cluster must not drag the bearing or inflate the size. Summing every
    # camera (the unconditional merge) read this pair at ~0.63 m.
    pics = _pictures()
    _disc(pics["front"], W / 2, H / 2, 3.0, 3.0, BEACON)
    _disc(pics["back"], W / 2, H / 2, 2.0, 2.0, BEACON)
    t = _leader(pics)
    assert abs(np.degrees(t.bearing)) < 0.5
    assert 0.68 < t.distance < 0.82


def test_beacon_colour_in_a_far_camera_is_not_merged():
    # Same guard for a non-opposite stray: a smaller disc at the left
    # camera's centre (bearing +90) leaves the front leader untouched.
    pics = _pictures()
    _disc(pics["front"], W / 2, H / 2, 3.0, 3.0, BEACON)
    _disc(pics["left"], W / 2, H / 2, 2.0, 2.0, BEACON)
    t = _leader(pics)
    assert abs(np.degrees(t.bearing)) < 0.5
    assert 0.68 < t.distance < 0.82
