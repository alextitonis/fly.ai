"""caption() confidence stays in 0..1 even when readout scores overflow."""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load_decode():
    reservoir = types.ModuleType("flybrain.reservoir")
    reservoir.Readout = object
    flybrain = types.ModuleType("flybrain")
    flybrain.reservoir = reservoir
    flytalk = types.ModuleType("flytalk")
    flytalk.BIN_S = 0.020
    flytalk.CONTEXTS = {"baseline": [], "mate": [], "threat": [], "food": []}
    flytalk.NAMES = list(flytalk.CONTEXTS)
    flytalk.sound_of = flytalk.speak = flytalk.windows = lambda *a, **k: None
    saved = {k: sys.modules.get(k) for k in ("flybrain", "flybrain.reservoir", "flytalk")}
    sys.modules.update({"flybrain": flybrain, "flybrain.reservoir": reservoir, "flytalk": flytalk})
    try:
        spec = importlib.util.spec_from_file_location("radio_decode", ROOT / "radio" / "decode.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


decode = _load_decode()


class _Readout:
    def __init__(self, scores):
        self.scores = np.asarray(scores, dtype=float)

    def predict(self, feats):
        return self.scores[None, :]


@pytest.mark.parametrize("scores,name,conf", [
    ([np.inf, 0.0, 0.0, 0.0], "baseline", 1.0),
    ([np.inf, np.inf, 0.0, 0.0], "baseline", 0.5),
    ([1e308, 1e308, 0.0, 0.0], "baseline", 0.5),
    ([np.nan, 2.0, 0.0, 0.0], "mate", 1.0),
    ([0.0, 0.0, 0.0, 0.0], "baseline", 0.25),
    ([1.0, 3.0, 0.0, 0.0], "mate", 0.75),
])
def test_caption_confidence_is_a_probability(scores, name, conf):
    got_name, got_conf = decode.caption(_Readout(scores), np.zeros(50, np.float32), 0.020)
    assert got_name == name
    assert got_conf == pytest.approx(conf)
    assert 0.0 <= got_conf <= 1.0
