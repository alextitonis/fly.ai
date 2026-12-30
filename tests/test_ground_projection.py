"""Ground estimates must follow the pixel ray through a square-pixel camera."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.blink import ForwardCamera, pixel_to_angles  # noqa: E402
from autonomy.core import Pose  # noqa: E402
from autonomy.detect import SmokeDetector, ground_point  # noqa: E402


def test_down_camera_projects_a_rectangle_at_constant_scale():
    # At 8 m with 90 degrees across, the footprint is 16 m wide by 12 m deep.
    cam = ForwardCamera(pitch=np.pi / 2)
    pose = Pose(2, 3, 8, 0, 0)
    np.testing.assert_allclose(ground_point(pose, cam, u=0.5, v=1), [-4, -1])


@pytest.mark.parametrize("height", [480, 360])
def test_smoke_location_follows_lower_frame_ray(monkeypatch, height):
    eye = SimpleNamespace(score=lambda frames: [0.9])
    monkeypatch.setitem(sys.modules, "smoke", SimpleNamespace(SmokeEye=lambda: eye, CUTOFF=0.5))
    detector = SmokeDetector(looks=1, every=1)
    pose = Pose(4, 2, 10, np.pi / 2, 0)
    cam = ForwardCamera(width=640, height=height)
    frame = np.zeros((height, cam.width, 3), np.uint8)
    # The hardware interface promises only pitch and horizontal field of view.
    hardware = SimpleNamespace(pitch=cam.pitch, hfov=cam.hfov)
    find, = detector.detect(frame, pose, hardware)
    _, depression = pixel_to_angles(cam.cx, cam.cy + 0.33 * height / 2, cam)
    np.testing.assert_allclose([find.x, find.y], [pose.x, pose.y + pose.z / np.tan(depression)])
