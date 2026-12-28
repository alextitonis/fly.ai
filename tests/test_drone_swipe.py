"""Regression test: script() must end with a still clip so the last swipe is counted."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def swipe_mod(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(DRONE_DIR))
    stubs = {"cv2": {}, "mujoco": {}, "gestures": {},
             "reflex": {"DEAD": 0.0, "OFFSET": 0.0, "TYPES": []},
             "brainview": {"BrainView": object},
             "sim": {"CRUISE": 0.0, "DroneSim": object},
             "flybrain": {"FlyBrain": object}}
    for name, attrs in stubs.items():
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        monkeypatch.setitem(sys.modules, name, mod)
    pil = types.ModuleType("PIL")
    for k in ("Image", "ImageDraw", "ImageFont"):
        setattr(pil, k, types.ModuleType(k))
    monkeypatch.setitem(sys.modules, "PIL", pil)
    sys.modules.pop("swipe", None)
    return importlib.import_module("swipe")


def test_script_ends_with_still_so_last_swipe_counts(swipe_mod) -> None:
    labels = swipe_mod.script(12, 4041)
    assert labels[-1] == "still"
    assert labels.count("swipe left") == 12
    assert labels.count("swipe right") == 12
    assert swipe_mod.script(1, 0)[-1] == "still"
