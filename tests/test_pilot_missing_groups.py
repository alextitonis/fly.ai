"""Pilot tolerates a brain whose groups are a subset of the motor groups.

Pilot.__init__ keeps only the groups the brain actually has
(`{g: brain.groups[g] for g in GROUPS if g in brain.groups}`), but observe()
then indexed self.idx[g] for every name in GROUPS, so the first step on a
brain without, say, the steer groups raised KeyError instead of counting zero
spikes for that channel. A FlyBrain built from any brain.npz without all six
motor groups (the synthetic test brain only carries escape groups) hits this.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def pilot_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    sim = types.ModuleType("sim")
    sim.CRUISE = 1.0
    sim.DroneSim = object
    sim.Thing = object
    brainview = types.ModuleType("brainview")
    brainview.BrainView = object
    for name, mod in (("sim", sim), ("brainview", brainview)):
        monkeypatch.setitem(sys.modules, name, mod)
    sys.modules.pop("pilot", None)
    return importlib.import_module("pilot")


def test_observe_counts_zero_for_missing_groups(pilot_mod, make_brain):
    brain = make_brain(noise=False)                 # only escape_L / escape_R groups
    pilot = pilot_mod.Pilot(brain)
    pilot.observe(np.array([16]))                   # escape_L spike
    assert pilot.count("escape_L") == 1.0
    assert pilot.count("steer_L", "steer_R", "wind_L", "wind_R") == 0.0
