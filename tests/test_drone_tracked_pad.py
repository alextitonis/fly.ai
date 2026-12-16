"""TrackedPad holds the pad briefly, and only briefly (land.py)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.core import Pose  # noqa: E402
from autonomy.land import TrackedPad  # noqa: E402


class _Finder:
    def __init__(self):
        self.offset = None

    def find(self, frame, pose, camera):
        return self.offset


def _pose(t, z=0.5):
    return Pose(0.0, 0.0, z, 0.0, t)


def test_held_pad_expires_after_hold_low():
    finder = _Finder()
    pad = TrackedPad(finder)
    finder.offset = np.array([1.0, 0.0])
    assert pad.find(None, _pose(600.0), None) is not None
    finder.offset = None
    assert pad.find(None, _pose(603.0), None) is not None
    assert pad.find(None, _pose(605.0), None) is None


def test_pad_from_before_a_clock_restart_is_not_held():
    # seen at t=600 on one sortie; the next sortie's clock restarts near 0.
    # The held offset must expire at once, not when t climbs back past 600.
    finder = _Finder()
    pad = TrackedPad(finder)
    finder.offset = np.array([1.0, 0.0])
    assert pad.find(None, _pose(600.0), None) is not None
    finder.offset = None
    assert pad.find(None, _pose(1.0), None) is None
    assert pad.find(None, _pose(2.0), None) is None


def test_pad_with_a_nan_stamp_is_not_held():
    finder = _Finder()
    pad = TrackedPad(finder)
    finder.offset = np.array([1.0, 0.0])
    assert pad.find(None, _pose(600.0), None) is not None
    finder.offset = None
    assert pad.find(None, _pose(float("nan")), None) is None
