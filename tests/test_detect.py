"""SmokeDetector stale-score window (issue #195).

The detector's eye is stubbed: the defect is in the score windowing, not
in the model. Run with --noconftest: the repo conftest builds a flybrain
fixture and needs scipy.
"""
import sys
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def eye(monkeypatch):
    """Stub `smoke` so SmokeDetector.__init__ never loads the real model."""
    stub = types.ModuleType("smoke")
    stub.CUTOFF = 0.5

    class StubEye:
        def __init__(self):
            self.next_score = 0.9

        def score(self, pictures):
            return np.array([self.next_score])

    stub.SmokeEye = StubEye
    monkeypatch.setitem(sys.modules, "smoke", stub)
    from drone.autonomy.detect import SmokeDetector

    return SmokeDetector


@pytest.fixture
def cam():
    from drone.autonomy.core import Camera

    class TestCam(Camera):
        def frame(self):
            return np.zeros((96, 128, 3), dtype=np.uint8)

    return TestCam()


FRAME = np.zeros((96, 128, 3), dtype=np.uint8)


def look(det, score, x, y, t, cam):
    from drone.autonomy.core import Pose

    det.eye.next_score = score
    return det.detect(FRAME, Pose(x, y, 10.0, 0.0, t), cam)


def test_stale_scores_do_not_confirm(eye, cam):
    """Issue #195: five high looks, a long gap, one high look at a new
    place must NOT confirm a fire there — only one frame was seen there."""
    det = eye(looks=6, cutoff=0.5, every=1)
    for i in range(5):
        assert look(det, 0.9, 0.0, 0.0, 0.5 * i, cam) == []
    assert look(det, 0.9, 100.0, 100.0, 300.0, cam) == []


def test_six_close_high_scores_confirm(eye, cam):
    """Control: six high looks close together still confirm, at the place
    they were seen."""
    det = eye(looks=6, cutoff=0.5, every=1)
    for i in range(5):
        assert look(det, 0.9, 0.0, 0.0, 0.5 * i, cam) == []
    got = look(det, 0.9, 0.0, 0.0, 2.5, cam)
    assert len(got) == 1 and got[0].kind == "fire"
    assert got[0].confidence == pytest.approx(0.9)


def test_five_fresh_after_gap_do_not_confirm(eye, cam):
    """Five high, gap, five fresh high at a new place: still only five
    in-window scores, so no confirmation yet."""
    det = eye(looks=6, cutoff=0.5, every=1)
    for i in range(5):
        look(det, 0.9, 0.0, 0.0, 0.5 * i, cam)
    for i in range(5):
        assert look(det, 0.9, 100.0, 100.0, 300.0 + 0.5 * i, cam) == []


def test_gap_then_six_fresh_confirm_at_new_place(eye, cam):
    """Five high, gap, six fresh high: confirms, and the reported position
    is the new place, from the fresh window only."""
    det = eye(looks=6, cutoff=0.5, every=1)
    for i in range(5):
        look(det, 0.9, 0.0, 0.0, 0.5 * i, cam)
    for i in range(5):
        assert look(det, 0.9, 100.0, 100.0, 300.0 + 0.5 * i, cam) == []
    got = look(det, 0.9, 100.0, 100.0, 302.5, cam)
    assert len(got) == 1
    assert got[0].x == pytest.approx(98.48, abs=0.01) and got[0].y == pytest.approx(100.0)


def test_low_scores_never_confirm(eye, cam):
    """Sanity: six low looks stay below the cutoff."""
    det = eye(looks=6, cutoff=0.5, every=1)
    for i in range(6):
        assert look(det, 0.1, 0.0, 0.0, 0.5 * i, cam) == []
