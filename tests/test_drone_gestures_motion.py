"""Regression test: motion() must not pair opposite picture edges (np.roll wrap)."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def gestures_mod(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(DRONE_DIR))
    cv2 = types.ModuleType("cv2")
    cv2.GaussianBlur = lambda src, ksize, sigma: src  # identity: isolate the correlator
    monkeypatch.setitem(sys.modules, "cv2", cv2)
    flybrain = types.ModuleType("flybrain")
    flybrain.FlyBrain = object
    data = types.ModuleType("flybrain.data")
    data.DATA = Path(".")
    flybrain.data = data
    monkeypatch.setitem(sys.modules, "flybrain", flybrain)
    monkeypatch.setitem(sys.modules, "flybrain.data", data)
    sys.modules.pop("gestures", None)
    return importlib.import_module("gestures")


def test_no_motion_invented_across_the_edge(gestures_mod) -> None:
    frames = np.zeros((3, gestures_mod.H, gestures_mod.W), np.float32)
    frames[1, 24, 62] = 1.0   # bright spot appears near the right edge
    frames[2, 24, 62] = 1.0   # it stays
    frames[2, 24, 0] = 1.0    # an unrelated spot appears at the left edge
    out = gestures_mod.motion(frames)
    # ON polarity, rightward direction: the left-edge appearance must not read as
    # rightward motion at the right edge.
    assert out[2, 0, 0].max() < 1e-6
