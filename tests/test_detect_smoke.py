"""A non-finite smoke score is no evidence, not a fire."""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.detect import SmokeDetector  # noqa: E402


def _detector(scores):
    det = SmokeDetector.__new__(SmokeDetector)   # no smoke.py model: the eye is faked below
    it = iter(scores)
    det.eye = SimpleNamespace(score=lambda frames: [next(it)])
    det.cutoff = 0.5
    det.scores = deque(maxlen=2)
    det.max_gap = 10.0
    det.every, det.n = 1, 0
    return det


def _look(det, t):
    pose = SimpleNamespace(x=0.0, y=0.0, z=10.0, heading=0.0, t=t)
    camera = SimpleNamespace(pitch=np.radians(30), hfov=np.radians(70))
    return det.detect(np.zeros((4, 4, 3), np.uint8), pose, camera)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_score_reports_no_fire(bad):
    det = _detector([0.9, bad])
    assert _look(det, 0.0) == []
    assert _look(det, 0.5) == []          # before: NaN mean slipped past mean < cutoff; inf mean cleared it


def test_finite_scores_still_report_a_fire():
    det = _detector([0.9, 0.9])
    assert _look(det, 0.0) == []
    found = _look(det, 0.5)
    assert len(found) == 1 and found[0].kind == "fire" and found[0].confidence == pytest.approx(0.9)
