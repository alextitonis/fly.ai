"""Reporter: a fractional confirm threshold still emits the confirmed find."""
from __future__ import annotations

import sys
from pathlib import Path

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.core import Detection  # noqa: E402
from autonomy.report import Reporter  # noqa: E402


def _sighting(t: float) -> Detection:
    return Detection("fire", 10.0, 20.0, 0.9, t, "test")


def test_fractional_confirm_emits_at_the_next_whole_sighting():
    reporter = Reporter(confirm=2.5)
    reporter.add(_sighting(0.0))
    reporter.add(_sighting(1.0))
    assert reporter.take_new() == []
    reporter.add(_sighting(2.0))
    new = reporter.take_new()
    assert len(new) == 1
    assert new[0]["sightings"] == 3
    assert reporter.confirmed()[0]["sightings"] == 3
