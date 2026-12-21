"""Fly.features refuses a corrupt monster bearing/size instead of full drive."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("doom_fly", ROOT / "doom" / "fly.py")
doom_fly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doom_fly)


class _Brain:
    dt = 0.020

    def cells(self, types, side=None):
        return np.array([0])


def _fly():
    eye = {"x": np.array([0.25, 0.75]), "y": np.array([0.5, 0.5])}
    return doom_fly.Fly(_Brain(), eye)


def _thing(bearing=0.0, size=0.5, shot=False):
    return SimpleNamespace(key=1, bearing=bearing, size=size, shot=shot)


@pytest.mark.parametrize("bearing,size", [
    (float("nan"), 0.5), (float("inf"), 0.5), (0.0, float("nan")),
    (0.0, float("inf")), (0.0, -0.1),
])
def test_features_refuses_corrupt_monster(bearing, size):
    with pytest.raises(ValueError, match="bearing/size"):
        _fly().features([_thing(bearing, size)])


def test_features_normal_monster_still_drives():
    inject = _fly().features([_thing()])
    assert inject and all(0 < v <= doom_fly.DEFAULT["cap"] for _, v in inject)
