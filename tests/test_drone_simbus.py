"""SimBus delivery: each broadcast is tried once per receiver."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.team import SimBus, SimLink  # noqa: E402


def test_late_collecting_receiver_still_gets_its_try():
    bus = SimBus(0, delay=0.5, loss=0.0)
    for i in range(3):
        SimLink(bus, i, lambda: 0.0, lambda: np.zeros(2))
    bus.post(0, 0.0, np.zeros(2), {"id": 0})
    # Drone 1 collects long after the message was due; that must not prune
    # it before drone 2 has had its own try.
    assert bus.collect(1, 6.0, np.zeros(2)) == [{"id": 0}]
    assert bus.collect(2, 6.1, np.zeros(2)) == [{"id": 0}]
    # Once everyone has tried, the message is gone.
    assert bus.collect(1, 6.2, np.zeros(2)) == []
    assert bus.collect(2, 6.2, np.zeros(2)) == []
