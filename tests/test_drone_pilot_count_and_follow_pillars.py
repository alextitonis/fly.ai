"""Regression tests for Pilot.count empty/zero-window handling and FollowSenses 1-to-1 pillar matching."""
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
def drone_mods(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    sim = types.ModuleType("sim")
    sim.CRUISE = 1.0
    sim.DroneSim = object
    sim.Thing = _Thing
    sim_world = types.ModuleType("sim.world")
    sim_world.BEACONS = {}
    sim_world.LEADER_RADIUS = 0.1
    sim_world.LEADER_RANGE = 5.0
    sim_world.PILLAR_RADIUS = 0.15
    sim_world.Leader = object
    sim_world._segment_gap = lambda *a: 1.0
    eyes_mod = types.ModuleType("eyes")
    eyes_mod.PixelEyes = object
    brainview = types.ModuleType("brainview")
    brainview.BrainView = object
    flybrain = types.ModuleType("flybrain")
    flybrain.FlyBrain = object
    flybrain_eyes = types.ModuleType("flybrain.eyes")

    def _feature_detectors(brain):
        side = {"L": np.array([0]), "R": np.array([1])}
        return types.SimpleNamespace(chase=side, loom=side, cells={"threat": side})

    flybrain_eyes.FeatureDetectors = _feature_detectors
    for name, mod in (
        ("sim", sim),
        ("sim.world", sim_world),
        ("eyes", eyes_mod),
        ("brainview", brainview),
        ("flybrain", flybrain),
        ("flybrain.eyes", flybrain_eyes),
    ):
        monkeypatch.setitem(sys.modules, name, mod)
    sys.modules.pop("follow", None)
    sys.modules.pop("pilot", None)
    pilot_mod = importlib.import_module("pilot")
    follow_mod = importlib.import_module("follow")
    return pilot_mod, follow_mod


class _StubBrain:
    n = 6

    def __init__(self):
        self.groups = {
            "steer_L": np.array([0]),
            "steer_R": np.array([1]),
            "backward_L": np.array([2]),
            "backward_R": np.array([3]),
            "escape_L": np.array([4]),
            "escape_R": np.array([5]),
        }

    def cells(self, types_, side):
        return np.array([0 if side == "L" else 1])


def test_pilot_count_and_command_handle_empty_history_and_zero_window(drone_mods):
    pilot_mod, follow_mod = drone_mods
    brain = _StubBrain()
    pilot = pilot_mod.Pilot(brain)
    assert pilot.count("steer_L") == 0.0
    cmd = pilot.command(0.0, 1.0)
    assert cmd == {"forward": pilot_mod.CRUISE_SPEED, "climb": 0.0, "yaw_rate": 0.0}

    fp = follow_mod.FollowPilot(brain)
    assert fp.command(0.0, 1.0)["forward"] == follow_mod.FOLLOW_SPEED

    pilot.observe(np.array([0, 4]))
    assert pilot.count("steer_L") == 1.0
    assert pilot.count("steer_L", window=0) == 0.0
    with pytest.raises(ValueError):
        pilot.count("steer_L", window=-1)
    with pytest.raises(ValueError):
        pilot.count("not_a_group", window=0)


def test_follow_senses_matches_nearby_pillars_one_to_one(drone_mods):
    _, follow_mod = drone_mods
    fs = follow_mod.FollowSenses(_StubBrain())

    # Step 1: a distant small pillar sits at bearing +0.20 rad.
    fs.inject([_Thing("pillar", 0.20, 3.0, 0.14)], match_pillars=True)
    assert fs.last["loomL"] == 0.0

    # Step 2: the distant pillar stays steady at +0.20 rad while a larger closer pillar
    # appears nearby at +0.25 rad (within 0.1 rad). The new pillar must not steal the
    # distant pillar's previous size and trigger a false looming spike on entry.
    fs.inject(
        [_Thing("pillar", 0.20, 3.0, 0.14), _Thing("pillar", 0.25, 0.8, 0.45)],
        match_pillars=True,
    )
    assert fs.last["loomL"] == 0.0
