"""Tests for drone/choose.py Chooser hue bucketing across the 0/360 wrap."""
import importlib
import sys
import types
from pathlib import Path

import pytest


@pytest.fixture
def choose_mod(monkeypatch):
    drone_dir = Path(__file__).resolve().parents[1] / "drone"
    monkeypatch.syspath_prepend(str(drone_dir))
    # Stub heavy optional simulation/rendering dependencies so CPU tests run without mujoco.
    if "mujoco" not in sys.modules:
        monkeypatch.setitem(sys.modules, "mujoco", types.ModuleType("mujoco"))
    sys.modules.pop("choose", None)
    return importlib.import_module("choose")


def test_chooser_key_wraps_red_across_0_and_360(choose_mod):
    Chooser = choose_mod.Chooser
    assert Chooser.key(0.0) == 0
    assert Chooser.key(1.0) == 0
    assert Chooser.key(10.0) == 0
    assert Chooser.key(350.0) == 0
    assert Chooser.key(359.0) == 0
    assert Chooser.key(360.0) == 0
    assert Chooser.key(359.0) == Chooser.key(1.0)


def test_chooser_key_has_nine_even_buckets_and_pick_shares_red_value(choose_mod):
    Chooser = choose_mod.Chooser
    buckets = {Chooser.key(h) for h in range(0, 360, 5)}
    assert buckets == set(range(9))

    dummy = types.SimpleNamespace(kc=[])
    chooser = Chooser(dummy)
    chooser.value[Chooser.key(359.0)] = 0.4
    chooser.value[Chooser.key(150.0)] = 0.0
    picked = chooser.pick([{"hue": 150.0, "size": 10.0}, {"hue": 1.0, "size": 1.0}])
    assert picked is not None and picked["hue"] == 1.0
