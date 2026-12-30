"""Regression tests for drone/novel.py Watcher look progression across shapes in flight."""
from __future__ import annotations

import argparse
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
def novel_env(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))

    sim = types.ModuleType("sim")
    sim.Thing = _Thing
    sim_world = types.ModuleType("sim.world")
    sim_world.BEACONS = {"leader": (0.1, 0.9, 0.3, 1.0), "decoy": (0.9, 0.1, 0.8, 1.0)}
    sim_world.SHIRTS = sim_world.BEACONS
    sim.world = sim_world

    drive_log: list[tuple[float, float]] = []
    clock = {"t": -1.0}

    class _FakeBrain:
        def __init__(self, **kw):
            self.n = 6
            self.batch = kw.get("batch", 1)
            self.dt = 0.02
            self.v = np.zeros((self.n, self.batch), dtype=np.float32)
            self.cell_type = np.array(["VPN0", "VPN1", "KCg-d", "KCg-d", "APL", "DNa02"])

        def step(self, eye_drive=None, inject=()):
            fired = []
            if self.v[0, 0] > 0.5:
                fired.append(2)
            if self.v[1, 0] > 0.5:
                fired.append(3)
            self.v[:] = 0.0
            return np.array(fired, dtype=np.int64)

    class _FakeColours:
        def __init__(self, brain):
            self.brain = brain
            self.cells = np.array([0, 1], dtype=np.int64)
            self.kc = np.array([2, 3], dtype=np.int64)
            self.all_kc = np.array([2, 3], dtype=np.int64)
            self.where = np.array([-1, -1, 0, 1, -1, -1], dtype=np.int64)

        def drive(self, hue: float) -> np.ndarray:
            if clock["t"] >= 0.0:
                drive_log.append((clock["t"], float(hue)))
            d0 = max(0.0, float(np.cos(np.radians(hue - 140.0)))) * 2.0
            d1 = max(0.0, float(np.cos(np.radians(hue - 308.0)))) * 2.0
            return np.array([d0, d1], dtype=np.float32)

    pil = types.ModuleType("PIL")
    for attr in ("Image", "ImageDraw", "ImageFont"):
        setattr(pil, attr, types.SimpleNamespace())
    brainview = types.ModuleType("brainview")
    brainview.BrainView = object
    follow = types.ModuleType("follow")
    follow.TURN_GAIN = 1.5
    follow.TopMap = object
    follow.FollowSenses = lambda brain: types.SimpleNamespace(
        inject=lambda things, match_pillars=True: [], leader_size=None, pillars=[]
    )
    follow.FollowPilot = lambda brain: types.SimpleNamespace(
        observe=lambda fired: None,
        command=lambda t, z: {"forward": 0.0, "climb": 0.0, "yaw_rate": 0.0},
    )
    pilot_mod = types.ModuleType("pilot")
    pilot_mod.TURN_GAIN = 1.5
    imprint = types.ModuleType("imprint")
    imprint.A, imprint.B, imprint.ROUNDS, imprint.KC_OFFSET = 150.0, 300.0, 4, -0.2
    imprint.Colours = _FakeColours
    flybrain = types.ModuleType("flybrain")
    flybrain.FlyBrain = _FakeBrain
    flytalk = types.ModuleType("flytalk")
    flytalk.rewire = lambda brain, seed=0: None
    learning = types.ModuleType("learning")
    eyes_mod = types.ModuleType("eyes")
    eyes_mod.hue_of = lambda rgb: 140.0 if rgb[1] > rgb[0] else 308.0

    state = {"schedule": None, "drive_log": drive_log}

    class _FakeColourEyes:
        def __init__(self, size_scale, seed=0):
            pass

        def shapes(self, pics):
            t = pics["t"]
            if state["schedule"] is not None:
                return [], state["schedule"](t)
            return [], [
                {"hue": 140.0, "bearing": -0.2, "size": 0.3, "n": 20},
                {"hue": 308.0, "bearing": 0.2, "size": 0.3, "n": 20},
            ]

    eyes_mod.ColourEyes = _FakeColourEyes

    class _FakeSim:
        def __init__(self, **kw):
            self.t = 0.0
            clock["t"] = 0.0
            self.dt = 0.02
            self.pos = np.array([0.0, 0.0, 1.0])
            self.crashed = False
            self.data = types.SimpleNamespace(time=0.0)

        def eyes(self):
            return {"t": self.t}

        def step(self, **cmd):
            self.t = round(self.t + self.dt, 6)
            clock["t"] = self.t
            self.data.time = self.t

        def reset(self):
            self.crashed = False

        def close(self):
            clock["t"] = -1.0

    sim.DroneSim = _FakeSim

    for name, mod in (
        ("sim", sim),
        ("sim.world", sim_world),
        ("PIL", pil),
        ("brainview", brainview),
        ("follow", follow),
        ("pilot", pilot_mod),
        ("imprint", imprint),
        ("flybrain", flybrain),
        ("flytalk", flytalk),
        ("learning", learning),
        ("eyes", eyes_mod),
    ):
        monkeypatch.setitem(sys.modules, name, mod)

    for mod_name in ("choose", "novel"):
        sys.modules.pop(mod_name, None)
    novel = importlib.import_module("novel")
    return novel, state


def test_watcher_alternates_across_trained_and_novel_shapes_in_flight(novel_env) -> None:
    """After finishing look #1 on shape[0], Watcher must clear Chooser.look so look #2 inspects shape[1]."""
    novel, _ = novel_env
    args = argparse.Namespace(seed=7301, train="A", seconds=2.45, new_below=0.55)
    res = novel.fly(args)

    assert res["looks_trained"] == 2
    assert res["looks_other"] == 2
    assert res["trained_says_new"] == 0.0
    assert res["other_says_new"] == 1.0


def test_watcher_clears_latched_look_when_shape_vanishes_mid_look(novel_env) -> None:
    """If the watched shape disappears mid-look and no shapes remain, Watcher must stop driving the vanished shape."""
    novel, state = novel_env
    state["schedule"] = lambda t: [{"hue": 308.0, "bearing": 0.2, "size": 0.3, "n": 20}] if t < 0.29 else []
    args = argparse.Namespace(seed=7301, train="A", seconds=1.2, new_below=0.55)
    res = novel.fly(args)

    assert res["looks_trained"] == 0
    assert res["looks_other"] == 0
    ghost_drives = [t for t, _ in state["drive_log"] if t >= 0.34]
    assert ghost_drives == []
