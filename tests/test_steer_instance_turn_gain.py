import sys
import types
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parents[1] / "drone"


def test_brain_steer_isolates_per_instance_turn_gain(monkeypatch):
    monkeypatch.syspath_prepend(str(DRONE_DIR))
    monkeypatch.syspath_prepend(str(DRONE_DIR.parent))

    @dataclass
    class FakeThing:
        kind: str
        bearing: float
        distance: float
        size: float

    fake_sim = types.ModuleType("sim")
    fake_sim.CRUISE = 1.5
    fake_sim.DroneSim = object
    fake_sim.Thing = FakeThing
    fake_sim_world = types.ModuleType("sim.world")
    fake_sim_world.BEACONS = ()
    fake_sim_world.LEADER_RADIUS = 0.1
    fake_sim_world.LEADER_RANGE = 5.0
    fake_sim_world.PILLAR_RADIUS = 0.15
    fake_sim_world.Leader = object
    fake_sim_world._segment_gap = lambda *a: 1.0
    fake_eyes = types.ModuleType("eyes")
    fake_eyes.PixelEyes = object
    fake_bv = types.ModuleType("brainview")
    fake_bv.BrainView = object

    class FakeBrain:
        def __init__(self, seed, sensory_input=False):
            self.dt = 0.02
            self.n = 4
            self.groups = {}

        def cells(self, names, side=None):
            return np.array([0], dtype=int)

        def step(self, *args, **kwargs):
            return np.array([], dtype=int)

    fake_fb = types.ModuleType("flybrain")
    fake_fb.FlyBrain = FakeBrain
    fake_fb_eyes = types.ModuleType("flybrain.eyes")
    fake_fb_eyes.FeatureDetectors = object

    for mod_name, mod_obj in (
        ("sim", fake_sim),
        ("sim.world", fake_sim_world),
        ("eyes", fake_eyes),
        ("brainview", fake_bv),
        ("flybrain", fake_fb),
        ("flybrain.eyes", fake_fb_eyes),
    ):
        monkeypatch.setitem(sys.modules, mod_name, mod_obj)

    import pilot as pilot_module
    import follow as follow_module
    from types import SimpleNamespace
    from autonomy.steer import BrainSteer

    class FakeSenses:
        def __init__(self, brain):
            pass

        def inject(self, things):
            return []

    class FakeFollowPilot:
        def __init__(self, brain):
            pass

        def observe(self, fired):
            pass

        def command(self, t, z):
            return {"forward": 0.5, "climb": 0.0, "yaw_rate": pilot_module.TURN_GAIN * 1.0}

    monkeypatch.setattr(follow_module, "FollowSenses", FakeSenses)
    monkeypatch.setattr(follow_module, "FollowPilot", FakeFollowPilot)

    baseline_global = pilot_module.TURN_GAIN
    slow = BrainSteer(seed=1, turn_gain=0.35)
    fast = BrainSteer(seed=2, turn_gain=1.80)
    default_steer = BrainSteer(seed=3)

    assert pilot_module.TURN_GAIN == baseline_global

    pose = SimpleNamespace(t=1.0, xy=np.array([0.0, 0.0]), z=2.0, heading=0.0)
    goal = np.array([5.0, 1.0])

    assert slow.command(pose, goal, 2.0).yaw_rate == pytest.approx(0.35)
    assert fast.command(pose, goal, 2.0).yaw_rate == pytest.approx(1.80)
    assert default_steer.command(pose, goal, 2.0).yaw_rate == pytest.approx(follow_module.TURN_GAIN)
    assert pilot_module.TURN_GAIN == baseline_global
