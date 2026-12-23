"""SmokeDetector: a non-finite or out-of-range score is no evidence, not a fire."""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

import numpy as np
import pytest

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.core import Camera, Pose  # noqa: E402
from autonomy.detect import SmokeDetector  # noqa: E402


class _Cam(Camera):
    pitch = 0.5
    hfov = 1.2

    def frame(self):
        return None


def _detector(score, cutoff=0.5):
    # Bypass __init__: it loads the real smoke model, which a unit test must not need.
    d = SmokeDetector.__new__(SmokeDetector)
    d.eye = type("Eye", (), {"score": lambda self, pictures: [score]})()
    d.cutoff = cutoff
    d.scores = deque(maxlen=2)
    d.max_gap = 10.0
    d.every, d.n = 1, 0
    return d


def _looks(d, pose=None):
    frame = np.zeros((2, 2, 3), np.uint8)
    out = []
    for t in (0.0, 0.5):
        p = pose or Pose(0.0, 0.0, 6.0, 0.0, t)
        p.t = t
        out = d.detect(frame, p, _Cam())
    return out


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf"), 1.5, -0.1])
def test_a_score_that_is_not_a_probability_is_no_fire(score):
    # NaN used to confirm a fire: `mean < cutoff` is False for a NaN mean.
    assert _looks(_detector(score)) == []


def test_a_cutoff_that_is_not_a_probability_is_no_fire():
    assert _looks(_detector(0.1, cutoff=float("nan"))) == []


def test_a_non_finite_ground_point_is_no_fire():
    assert _looks(_detector(0.9), pose=Pose(float("nan"), 0.0, 6.0, 0.0, 0.0)) == []


def test_a_real_high_score_still_confirms_a_fire():
    out = _looks(_detector(0.9))
    assert len(out) == 1
    assert out[0].kind == "fire"
    assert out[0].confidence == pytest.approx(0.9)
    assert np.isfinite([out[0].x, out[0].y]).all()
    assert _looks(_detector(0.1)) == []
