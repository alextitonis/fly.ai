"""An unknown frame time must not blind the dock blink reader for good.

One frame stamped inf used to poison the track it landed on: the inf sample
is never trimmed (t - inf is never past the keep window) and makes the
sample span negative, so that spot could never lock again, however clean
the code after it. blink_on crashed on the same stamps.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.blink import PERIOD, BlinkReader, ForwardCamera, blink_on, paint_lamp  # noqa: E402


def _locked_frames(poison_t=None):
    rng = np.random.default_rng(211)
    w, h, fps = 160, 120, 25.0
    reader = BlinkReader(ForwardCamera(w, h))
    bg = rng.integers(30, 70, size=(h, w, 3), dtype=np.uint8)
    if poison_t is not None:
        frame = bg.copy()
        paint_lamp(frame, 80.0, 60.0, 6.0)
        assert reader.observe(frame, poison_t) == []
    locked = 0
    for i in range(int(2.3 * PERIOD * fps)):
        t = i / fps
        frame = bg.copy()
        if blink_on(t):
            paint_lamp(frame, 80.0, 60.0, 6.0)
        if t >= PERIOD and reader.observe(frame, t):
            locked += 1
    return locked


def test_unknown_time_is_not_lit():
    for t in (math.nan, math.inf, -math.inf):
        assert blink_on(t) is False
    assert blink_on(0.0, t0=math.nan) is False
    assert blink_on(0.0, rate=math.inf) is False
    assert blink_on(1e308, t0=-1e308) is False   # finite stamps, overflowing difference
    assert blink_on(1e308, rate=2.0) is False    # finite stamps, overflowing product
    for t in (None, "soon", 10**400):      # malformed stamps are unknown, not a crash
        assert blink_on(t) is False
    assert blink_on(0.0, t0=None) is False
    assert blink_on(0.0, rate="fast") is False
    assert blink_on(0.0) is True           # ordinary control: first bit is 1


def test_unknown_stamp_does_not_poison_the_track():
    assert _locked_frames() > 0            # ordinary control locks
    for poison_t in (math.inf, -math.inf, math.nan, None, "soon", 10**400):
        assert _locked_frames(poison_t) > 0
