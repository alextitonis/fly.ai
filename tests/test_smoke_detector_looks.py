"""pytest tests/test_smoke_detector_looks.py -q -- drone/autonomy/detect.py: SmokeDetector(looks=0)
confirms fire on every eligible frame, with NaN confidence (issue #229).

With looks=0 the deque(maxlen=0) can never hold a score: appending discards it, len stays 0, and
0 < 0 is False, so the "wait for a full window" half of the gate never fires. np.mean([]) is NaN
and NaN < cutoff is also False, so the second half never fires either. Every eligible frame then
emits a fire Detection with confidence NaN, no matter what the model scored (a score of 0.0 still
"confirms" a fire). every=0 is the same class of hole: self.n % 0 raises ZeroDivisionError on the
first eligible tick.

The fix rejects looks < 1 and every < 1 in __init__ with a clear error, before the model is built.
smoke is stubbed: the detector imports it lazily in __init__, so a fake module in sys.modules is
enough and no model weights are loaded.
"""
import math
import sys
import types

import numpy as np
import pytest

from drone.autonomy.detect import SmokeDetector


class _FakeEye:
    def __init__(self, score=0.0):
        self.score_value = score

    def score(self, frames):
        return [self.score_value]


@pytest.fixture(autouse=True)
def _stub_smoke(monkeypatch):
    smoke = types.ModuleType("smoke")
    smoke.CUTOFF = 0.5
    smoke.SmokeEye = lambda: _FakeEye()
    monkeypatch.setitem(sys.modules, "smoke", smoke)


class _Camera:
    hfov = np.radians(60.0)
    pitch = np.radians(-20.0)


class _Pose:
    x = 0.0
    y = 0.0
    z = 6.0
    heading = 0.0
    t = 1.0


def _detector(looks=6, every=25, score=0.0, cutoff=0.5):
    det = SmokeDetector(looks=looks, cutoff=cutoff, every=every)
    det.eye = _FakeEye(score)
    return det


def _frame():
    return np.zeros((240, 320, 3), dtype=np.uint8)


def test_looks_zero_raises_instead_of_emitting_nan_fire():
    # On base this constructed fine and every eligible frame emitted a fire Detection
    # with confidence NaN, even with the model scoring 0.0.
    with pytest.raises(ValueError, match="looks must be >= 1"):
        SmokeDetector(looks=0, cutoff=0.5, every=1)
    with pytest.raises(ValueError, match="looks must be >= 1"):
        SmokeDetector(looks=-3, cutoff=0.5, every=1)


def test_every_zero_raises_instead_of_dividing_by_zero():
    # On base this constructed fine and the first eligible tick raised ZeroDivisionError
    # at self.n % self.every.
    with pytest.raises(ValueError, match="every must be >= 1"):
        SmokeDetector(looks=6, cutoff=0.5, every=0)
    with pytest.raises(ValueError, match="every must be >= 1"):
        SmokeDetector(looks=6, cutoff=0.5, every=-1)


def test_looks_one_below_cutoff_emits_nothing():
    det = _detector(looks=1, every=1, score=0.0)
    assert det.detect(_frame(), _Pose(), _Camera()) == []


def test_looks_one_at_cutoff_emits_fire_with_real_confidence():
    det = _detector(looks=1, every=1, score=0.9)
    out = det.detect(_frame(), _Pose(), _Camera())
    assert len(out) == 1
    assert out[0].kind == "fire"
    assert out[0].confidence == pytest.approx(0.9)
    assert not math.isnan(out[0].confidence)


def test_default_window_still_waits_for_full_looks():
    det = _detector(looks=6, every=1, score=0.9)
    for _ in range(5):
        assert det.detect(_frame(), _Pose(), _Camera()) == []
    out = det.detect(_frame(), _Pose(), _Camera())
    assert len(out) == 1
    assert out[0].confidence == pytest.approx(0.9)
