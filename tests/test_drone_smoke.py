"""Regression test: clips() survives an unreadable last clip (and no clips at all)."""
from __future__ import annotations

import importlib
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def smoke_mod(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(DRONE_DIR))
    for name in ("cv2", "joblib", "torch"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    for name, attrs in {
        "sklearn": {}, "sklearn.linear_model": {"LogisticRegression": object},
        "sklearn.pipeline": {"make_pipeline": lambda *a: None},
        "sklearn.preprocessing": {"StandardScaler": object},
        "torchvision": {}, "torchvision.models": {
            "MobileNet_V3_Small_Weights": types.SimpleNamespace(IMAGENET1K_V1=None),
            "mobilenet_v3_small": lambda **k: None},
    }.items():
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        monkeypatch.setitem(sys.modules, name, mod)
    sys.modules.pop("smoke", None)
    return importlib.import_module("smoke")


def test_clips_with_unreadable_last_clip_writes_json(smoke_mod, tmp_path, monkeypatch) -> None:
    root = tmp_path / "clips" / "x"
    (root / "fire").mkdir(parents=True)
    (root / "not_fire").mkdir(parents=True)
    (root / "fire" / "a.mp4").write_bytes(b"")
    (root / "not_fire" / "bad.mp4").write_bytes(b"")

    class FakeEye:
        def score(self, pictures):
            if not pictures:
                raise ValueError("need at least one array to stack")
            return np.array([0.9])

    monkeypatch.setattr(smoke_mod, "SmokeEye", FakeEye)
    monkeypatch.setattr(smoke_mod, "CLIPS", tmp_path / "clips")
    monkeypatch.setattr(smoke_mod, "OUT", tmp_path / "out")
    monkeypatch.setattr(smoke_mod, "frames_of",
                        lambda f, size=None: [] if f.name == "bad.mp4" else [np.zeros((3, 3, 3), np.uint8)])
    monkeypatch.setattr(smoke_mod, "pale_share", lambda p: 0.0)
    smoke_mod.clips("x")
    res = json.loads((tmp_path / "out" / "x.json").read_text())
    assert res["called_fire"] == 1 and res["called_not_fire"] == 0
    assert res["clips"][-1]["name"] == "bad"
