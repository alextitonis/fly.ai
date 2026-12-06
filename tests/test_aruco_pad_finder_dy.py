"""pytest tests/test_aruco_pad_finder_dy.py -q -- drone/autonomy/land.py: ArucoPadFinder mirrors the marker's
dy offset (issue #222).

The docstring says a marker's (dx, dy) runs along the marker's own x (its top edge, left to right) and y, so
y runs top edge -> bottom edge (TL->BL). The code built ey as [-ex[1], ex[0]], the +90 deg rotation of ex,
which points the opposite way: with an axis-aligned marker a dy=+0.5 config landed 0.5 m ahead of the marker
instead of 0.5 m behind it (error 2*dy). Latent in-repo because both configured markers use dy=0
(run_sim.py:159), but any non-zero dy lands on the wrong side.

The fix is ey = [ex[1], -ex[0]], the -90 deg rotation. cv2 is stubbed: the finder only needs detectMarkers
to return chosen corners, so the geometry is tested without OpenCV.
"""
import sys
import types

import numpy as np
import pytest

from drone.autonomy.land import ArucoPadFinder

# The finder imports cv2 lazily in __init__; a stub detector is enough for the geometry under test.
_CORNERS = np.array([[[140.0, 100.0], [180.0, 100.0], [180.0, 140.0], [140.0, 140.0]]])  # TL TR BR BL


class _FakeDetector:
    def detectMarkers(self, gray):
        return [_CORNERS], np.array([[0]]), None  # one marker, corners shaped (1, 4, 2) like OpenCV


class _FakeAruco:
    DICT_4X4_50 = 0

    @staticmethod
    def getPredefinedDictionary(dictionary):
        return object()

    @staticmethod
    def DetectorParameters():
        return object()

    @staticmethod
    def ArucoDetector(d, params):
        return _FakeDetector()


@pytest.fixture(autouse=True)
def _stub_cv2(monkeypatch):
    cv2 = types.ModuleType("cv2")
    cv2.aruco = _FakeAruco()
    cv2.COLOR_RGB2GRAY = 0
    cv2.cvtColor = lambda frame, code: np.zeros(frame.shape[:2], dtype=np.uint8)
    monkeypatch.setitem(sys.modules, "cv2", cv2)


class _Camera:
    hfov = np.radians(60.0)
    tilt = None


class _Pose:
    z = 6.0


def _find(markers):
    finder = ArucoPadFinder(markers)
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    return finder.find(frame, _Pose(), _Camera())


def test_dy_positive_lands_behind_the_marker_not_ahead():
    # Marker centre reads at ground (0, 0); dy=+0.5 must sit 0.5 m along TL->BL, i.e. behind (ahead < 0).
    # On base this returned (+0.5, 0.0): the mirrored side.
    out = _find({0: (0.0, 0.5)})
    assert out is not None
    assert np.allclose(out, [-0.5, 0.0])


def test_dy_negative_lands_ahead():
    out = _find({0: (0.0, -0.5)})
    assert out is not None
    assert np.allclose(out, [0.5, 0.0])


def test_dx_unchanged_by_the_fix():
    # dx runs along ex (TL->TR, picture right = ground -left), untouched by the ey sign fix.
    out = _find({0: (0.5, 0.0)})
    assert out is not None
    assert np.allclose(out, [0.0, -0.5])
