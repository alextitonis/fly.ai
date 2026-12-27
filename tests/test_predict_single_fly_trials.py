"""predict.trials recounts a single-fly brain's step() output as per-fly arrays.

FlyBrain.step returns a flat array of fired neuron indices when batch == 1 and a
list of per-fly arrays when batch > 1 (flybrain/brain.py:255-282).  bench() is
called with FlyBrain(batch=a.flies) and the CLI accepts `--flies 1`, so tally()
must wrap the flat array like the other drone callers do.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


class _OneFlyBrain:
    """Minimal brain with the documented batch-1 step() return: a flat array."""

    n, batch = 16, 1

    def reset(self, seed=None):
        pass

    def step(self, eye_drive=None, inject=()):
        return np.array([4, 5])          # two neurons fired in this fly


@pytest.fixture()
def predict_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    sim = types.ModuleType("sim")
    sim.CRUISE = 1.0
    sim.DroneSim = object
    sim.Thing = object
    world = types.ModuleType("sim.world")
    world.BEACONS = {}
    world.LEADER_RADIUS = 0.1
    world.LEADER_RANGE = 3.0
    world.PILLAR_RADIUS = 0.1
    world.Leader = object
    world._segment_gap = lambda *a, **k: 0.0
    sim.world = world
    brainview = types.ModuleType("brainview")
    brainview.BrainView = object
    for name, mod in (("sim", sim), ("sim.world", world), ("brainview", brainview)):
        monkeypatch.setitem(sys.modules, name, mod)
    for name in ("eyes", "pilot", "follow", "predict"):
        sys.modules.pop(name, None)
    return importlib.import_module("predict")


def test_trials_accepts_a_single_flat_fired_array(predict_mod):
    windows, sides, lean = predict_mod.trials(
        _OneFlyBrain(),
        {"L": np.array([1]), "R": np.array([2])},
        seed=0,
        reps=1,
        dna02={"L": np.array([4]), "R": np.array([5])},
    )
    assert sides.tolist() == [0, 1]                # one fly, left then right side
    counts = windows["0-0.1 s"]                    # 5 steps x 2 spikes each, both sides
    assert counts.shape == (2, 16)
    assert [int(row.sum()) for row in counts] == [5 * 2, 5 * 2]
