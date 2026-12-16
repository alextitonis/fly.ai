"""A non-finite detection is dropped, not logged as a confirmed find with NaN coordinates."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.core import Detection  # noqa: E402
from autonomy.report import Reporter  # noqa: E402


@pytest.mark.parametrize("field", ["x", "y", "confidence", "t"])
@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_detection_is_not_a_find(field, bad):
    r = Reporter(confirm=1)
    d = Detection("fire", 1.0, 2.0, 0.9, 3.0, "test")
    setattr(d, field, bad)
    r.add(d)
    assert r.finds == [] and r.take_new() == []


def test_finite_detection_still_confirms():
    r = Reporter(confirm=1)
    r.add(Detection("fire", 1.0, 2.0, 0.9, 3.0, "test"))
    assert len(r.confirmed()) == 1 and len(r.take_new()) == 1
