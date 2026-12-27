"""dopamine_rates reads a single-fly brain's step() output as one flat array.

FlyBrain.step returns a flat array of fired neuron indices when batch == 1 and a
list of per-fly arrays when batch > 1 (flybrain/brain.py:255-282).  The CLI
exposes `hear.py --dopamine --flies 1`, so dopamine_rates must wrap the flat
array like the other drone callers do.
"""
from __future__ import annotations

import importlib
import sys
import types

import numpy as np
import pytest

DRONE_DIR = __import__("pathlib").Path(__file__).resolve().parent.parent / "drone"


class _OneFlyBrain:
    """Minimal brain with the documented batch-1 step() return: a flat array."""

    dt, tau, n = 0.02, 0.1, 8

    def reset(self, seed=None):
        pass

    def step(self, eye_drive=None, inject=()):
        return np.array([2, 3])          # two neurons fired in this fly


@pytest.fixture()
def hear_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    sim = types.ModuleType("sim")
    sim.ARENA = 1.0
    sim.CRUISE = 1.0
    sim.DroneSim = object
    sim.Thing = object
    brainview = types.ModuleType("brainview")
    brainview.BrainView = object
    for name, mod in (("sim", sim), ("brainview", brainview)):
        monkeypatch.setitem(sys.modules, name, mod)
    for name in ("pilot", "hear"):
        sys.modules.pop(name, None)
    mod = importlib.import_module("hear")
    monkeypatch.setattr(mod, "ear", lambda brain, channel, side: np.array([0]))
    return mod


def test_dopamine_rates_accepts_a_single_flat_fired_array(hear_mod):
    conds, rates = hear_mod.dopamine_rates(
        _OneFlyBrain(), [np.array([2, 3])], seed=0, flies=1, channels=("JO-A",)
    )
    assert len(conds) == 3                          # silence, JO-A L, JO-A R
    assert rates.shape == (3, 1, 1)
    assert np.all(rates == 50.0)                   # 2 spikes per 0.02 s step = 50 Hz per neuron
