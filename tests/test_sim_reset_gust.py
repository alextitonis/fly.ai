"""A crash reset keeps the clock, so the next gust comes 3-6 s after the crash, not on the very next step (from #2127)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("mujoco")

DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE) not in sys.path:
    sys.path.insert(0, str(DRONE))
from sim.world import DroneSim  # noqa: E402


def test_reset_keeps_the_clock_and_the_gust_schedule():
    sim = DroneSim(seed=1, n_fruit=0)
    assert 3.0 <= sim.next_gust <= 6.0       # a fresh sim starts at 0 as before
    sim.data.time = 100.0
    sim.reset()
    assert sim.t == 100.0
    assert 103.0 <= sim.next_gust <= 106.0
    sim.step()
    assert not sim.wind.any()
