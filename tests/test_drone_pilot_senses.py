"""Regression tests for drone/pilot.py Senses looming (pillar identity across steps).

`sim.things()` drops pillars past the field edge, so the pillar list changes
membership as the drone turns. Looming growth must be measured against the same
pillar's size last step, matched by bearing (as follow.py matches its camera
pillars), not against whichever pillar held the same list position: a neighbour
leaving the field otherwise makes a steady pillar loom at full strength, and a
genuinely looming pillar can inherit a bigger pillar's last size and read zero.
"""
from __future__ import annotations

import importlib
import sys
import types
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@dataclass
class _Thing:
    kind: str
    bearing: float
    distance: float
    size: float


@pytest.fixture()
def pilot_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    sim = types.ModuleType("sim")
    sim.CRUISE = 1.0
    sim.DroneSim = object
    sim.Thing = _Thing
    brainview = types.ModuleType("brainview")
    brainview.BrainView = object
    flybrain = types.ModuleType("flybrain")
    flybrain.FlyBrain = object
    flybrain_eyes = types.ModuleType("flybrain.eyes")

    def _feature_detectors(brain):
        side = {"L": np.array([0]), "R": np.array([1])}
        return types.SimpleNamespace(chase=side, loom=side, cells={"threat": side})

    flybrain_eyes.FeatureDetectors = _feature_detectors
    for name, mod in (("sim", sim), ("brainview", brainview), ("flybrain", flybrain), ("flybrain.eyes", flybrain_eyes)):
        monkeypatch.setitem(sys.modules, name, mod)
    sys.modules.pop("pilot", None)
    return importlib.import_module("pilot")


class _StubBrain:
    def cells(self, types_, side):
        return np.array([0 if side == "L" else 1])


def _senses(pilot_mod):
    return pilot_mod.Senses(_StubBrain())


def _pillar(bearing: float, distance: float, size: float) -> _Thing:
    return _Thing("pillar", bearing, distance, size)


def test_pillar_leaving_the_field_does_not_make_its_neighbour_loom(pilot_mod) -> None:
    s = _senses(pilot_mod)
    far = _pillar(-2.7, 4.8, 0.05)      # near the field edge, listed first
    near = _pillar(0.3, 0.6, 0.40)
    s.inject([far, near])
    # The far pillar leaves the field; the near one grew by 0.005 rad only.
    s.inject([_pillar(0.3, 0.59, 0.405)])
    assert s.last["loomL"] == pytest.approx(0.005 * pilot_mod.LOOM_GAIN)


def test_pillar_leaving_the_field_does_not_mask_real_looming(pilot_mod) -> None:
    s = _senses(pilot_mod)
    big = _pillar(-2.7, 0.48, 0.50)
    near = _pillar(0.3, 0.6, 0.40)
    s.inject([big, near])
    # The big pillar leaves the field; the near one is closing fast (+0.05 rad).
    s.inject([_pillar(0.3, 0.53, 0.45)])
    assert s.last["loomL"] == pytest.approx(pilot_mod.CAP)


def test_growth_is_unchanged_when_the_pillars_stay_in_view(pilot_mod) -> None:
    s = _senses(pilot_mod)
    s.inject([_pillar(0.3, 0.6, 0.40)])
    # Same pillar after a small turn (bearings shift together), grown by 0.01.
    s.inject([_pillar(0.25, 0.58, 0.41)])
    assert s.last["loomL"] == pytest.approx(0.01 * pilot_mod.LOOM_GAIN)


def test_a_pillar_just_entered_does_not_loom(pilot_mod) -> None:
    s = _senses(pilot_mod)
    s.inject([_pillar(-0.4, 2.0, 0.12)])
    assert s.last["loomR"] == 0.0
    # A second, larger pillar enters: no previous size of its own, so no growth.
    s.inject([_pillar(-0.4, 2.0, 0.12), _pillar(0.9, 0.5, 0.47)])
    assert s.last["loomL"] == 0.0
