"""pytest tests/test_drone_eyes.py -q -- drone.eyes: a colourful shape split across a camera seam is one shape, not the larger half (same class as issue #240 for the leader beacon)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))

from drone.eyes import ColourEyes, use_cameras  # noqa: E402
from sim.world import BEACONS  # noqa: E402

W, H, R = 128, 96, 10
COLOUR = (np.asarray(BEACONS["leader"][:3]) * 255).astype(np.uint8)
HUE = 150.0  # hue of the leader green, in degrees


def _pictures(front_cx=None, left_cx=None):
    """Synthetic pictures: black everywhere except a saturated disc of radius
    10 px centred on column `front_cx` of the front camera and/or `left_cx`
    of the left camera. The front camera's left edge (column 0) and the left
    camera's right edge (column 127) both look at the 45-degree seam between
    them."""
    pics = {name: np.zeros((H, W, 3), dtype=np.uint8) for name in ("left", "front", "right", "back")}
    for name, cx in (("front", front_cx), ("left", left_cx)):
        if cx is None:
            continue
        ys, xs = np.mgrid[0:H, 0:W]
        pics[name][((xs - cx) ** 2 + (ys - H // 2) ** 2) <= R**2] = COLOUR
    return pics


def _shape(pics):
    use_cameras(("left", "front", "right", "back"))
    _, shapes = ColourEyes(1.0, seed=0).shapes(pics)
    near = [s for s in shapes if abs((s["hue"] - HUE + 180) % 360 - 180) < 20]
    assert len(near) == 1, f"expected exactly one shape of this hue, got {near}"
    return near[0]


def test_colour_shape_in_one_camera_reports_its_bearing():
    whole = _shape(_pictures(front_cx=(W - 1) / 2))
    assert abs(np.degrees(whole["bearing"])) < 1.0


def test_colour_shape_on_camera_seam_reports_seam_bearing_and_whole_disc_size():
    # the disc is centred exactly on the seam line between the cameras
    # (front column -0.5 / left column 127.5), so the two halves partition
    # the disc instead of both drawing its centre column
    whole = _shape(_pictures(front_cx=(W - 1) / 2))
    seam = _shape(_pictures(front_cx=-0.5, left_cx=W - 0.5))
    assert abs(np.degrees(seam["bearing"]) - 45.0) < 1.0
    assert abs(seam["n"] - whole["n"]) / whole["n"] < 0.05
    assert abs(seam["size"] - whole["size"]) / whole["size"] < 0.05


def test_two_separate_shapes_of_one_hue_stay_separate():
    # discs at ~20 deg (front camera) and ~70 deg (left camera): same hue,
    # far apart, so the seam merge must not join them into one shape
    use_cameras(("left", "front", "right", "back"))
    _, shapes = ColourEyes(1.0, seed=0).shapes(_pictures(front_cx=40.2, left_cx=86.8))
    near = [s for s in shapes if abs((s["hue"] - HUE + 180) % 360 - 180) < 20]
    assert len(near) == 2, f"expected two separate shapes, got {near}"
    bearings = sorted(np.degrees(s["bearing"]) for s in near)
    assert abs(bearings[0] - 20.0) < 2.0 and abs(bearings[1] - 70.0) < 2.0
