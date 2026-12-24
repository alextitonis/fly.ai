"""ColourEyes hue bins wrap at 360: a red at 355 and a red at 5 are one colour."""
import importlib.util
import sys
import types
from pathlib import Path
from unittest import mock

import numpy as np


def _load_eyes():
    sim = types.ModuleType("sim")
    sim.Thing = lambda kind, bearing, dist, size: (kind, bearing, dist, size)
    world = types.ModuleType("sim.world")
    world.LEADER_RADIUS = 0.1
    world.PILLAR_RADIUS = 0.1
    sim.world = world
    path = Path(__file__).resolve().parents[1] / "drone" / "eyes.py"
    spec = importlib.util.spec_from_file_location("eyes_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    # the stand-ins are only for this load: other tests must still get the real sim
    with mock.patch.dict(sys.modules, {"sim": sim, "sim.world": world}):
        spec.loader.exec_module(mod)
    return mod


eyes = _load_eyes()


def _shapes(squares):
    """squares: (rgb, top, left, side) on a black front picture."""
    img = np.zeros((96, 128, 3), np.uint8)
    for rgb, top, left, side in squares:
        img[top:top + side, left:left + side] = rgb
    saved = dict(eyes.CAMERAS)
    eyes.use_cameras(("front",))
    try:
        _, shapes = eyes.ColourEyes(1.0, seed=0).shapes({"front": img})
    finally:
        eyes.CAMERAS.clear()
        eyes.CAMERAS.update(saved)
    return shapes


def test_red_across_the_hue_wrap_is_one_colour():
    # hue ~355 (bigger piece) and hue ~5: the same red, either side of 0/360
    shapes = _shapes([((255, 0, 22), 10, 10, 12), ((255, 22, 0), 10, 60, 10)])
    assert len(shapes) == 1, shapes
    assert shapes[0]["n"] >= 12 * 12 - 20  # the bigger piece is the one kept


def test_distinct_colours_stay_distinct():
    shapes = _shapes([((255, 0, 0), 10, 10, 12), ((0, 255, 0), 10, 60, 10)])
    assert len(shapes) == 2, shapes


def test_same_hue_pieces_still_collapse_to_the_biggest():
    shapes = _shapes([((0, 255, 0), 10, 10, 12), ((0, 255, 0), 10, 60, 10)])
    assert len(shapes) == 1, shapes
