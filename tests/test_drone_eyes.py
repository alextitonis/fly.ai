"""pytest tests/test_drone_eyes.py -q -- drone.eyes: a leader beacon split across a camera seam is one beacon, not the larger half (issue #240)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))

from drone.eyes import PixelEyes, use_cameras  # noqa: E402
from sim.world import BEACONS  # noqa: E402

W, H, R = 128, 96, 10
COLOUR = (np.asarray(BEACONS["leader"][:3]) * 255).astype(np.uint8)


def _pictures(front_cx=None, left_cx=None):
    """Synthetic pictures: black everywhere except a beacon disc of radius 10 px
    centred on column `front_cx` of the front camera and/or `left_cx` of the
    left camera. The front camera's left edge (column 0) and the left camera's
    right edge (column 127) both look at the 45-degree seam between them."""
    pics = {name: np.zeros((H, W, 3), dtype=np.uint8) for name in ("left", "front", "right", "back")}
    for name, cx in (("front", front_cx), ("left", left_cx)):
        if cx is None:
            continue
        ys, xs = np.mgrid[0:H, 0:W]
        pics[name][((xs - cx) ** 2 + (ys - H // 2) ** 2) <= R**2] = COLOUR
    return pics


def _leader(pics):
    use_cameras(("left", "front", "right", "back"))
    out = [t for t in PixelEyes(BEACONS["leader"], seed=0).things(pics) if t.kind == "leader"]
    assert len(out) == 1, f"expected exactly one leader, got {out}"
    return out[0]


def test_whole_disc_in_one_camera_reports_its_bearing():
    whole = _leader(_pictures(front_cx=(W - 1) / 2))
    assert abs(np.degrees(whole.bearing)) < 1.0


def test_beacon_on_camera_seam_reports_seam_bearing_and_whole_disc_distance():
    whole = _leader(_pictures(front_cx=(W - 1) / 2))
    seam = _leader(_pictures(front_cx=0, left_cx=W - 1))
    assert abs(np.degrees(seam.bearing) - 45.0) < 1.0
    assert abs(seam.distance - whole.distance) / whole.distance < 0.05
    assert abs(seam.size - whole.size) / whole.size < 0.05
