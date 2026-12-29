"""A crash reset must not start a gust at once: reset() scheduled the next gust
from the keyframe's rewound clock (t=0) while every crash caller restores the
real clock, so at t=100 the first step after a crash always gusted."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np

DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE) not in sys.path:
    sys.path.insert(0, str(DRONE))
sys.modules.setdefault("mujoco", types.SimpleNamespace(
    mj_resetDataKeyframe=lambda model, data, key: setattr(data, "time", 0.0),
    mj_forward=lambda model, data: None,
))
from sim.world import DroneSim  # noqa: E402


def test_reset_keeps_clock_and_gust_schedule():
    sim = DroneSim.__new__(DroneSim)
    sim.model = types.SimpleNamespace(key=lambda name: types.SimpleNamespace(id=0))
    sim.data = types.SimpleNamespace(time=100.0, qpos=np.zeros(7))
    sim.control = types.SimpleNamespace(reset=lambda height: None)
    sim.fruit, sim.pillars, sim.rng = [], [], np.random.default_rng(1)
    sim.reset()                      # pilot.py then restores data.time = 100, now a no-op
    assert sim.t == 100.0
    assert 103.0 <= sim.next_gust <= 106.0   # first gust 3-6 s after the crash, not on the next step
