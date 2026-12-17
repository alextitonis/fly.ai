"""A corrupt caption-readout cache recalibrates instead of crashing every start."""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path


def _load_decode():
    # Stub the brain-side imports: this test is about the cache files only.
    reservoir = types.ModuleType("flybrain.reservoir")

    class Readout:
        cv_score = 0.5

        @classmethod
        def load(cls, path):
            raise ValueError("truncated readout")

    reservoir.Readout = Readout
    flybrain = types.ModuleType("flybrain")
    flybrain.reservoir = reservoir
    flytalk = types.ModuleType("flytalk")
    flytalk.BIN_S = 0.02
    flytalk.CONTEXTS = {"baseline": []}
    flytalk.NAMES = ["baseline"]
    flytalk.sound_of = flytalk.speak = flytalk.windows = lambda *a, **k: None
    sys.modules.update({"flybrain": flybrain, "flybrain.reservoir": reservoir, "flytalk": flytalk})
    path = Path(__file__).resolve().parent.parent / "radio" / "decode.py"
    spec = importlib.util.spec_from_file_location("radio_decode", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(tmp_path, monkeypatch, meta_text):
    decode = _load_decode()
    (tmp_path / "readout.json").write_text(meta_text)
    (tmp_path / "readout.npz").write_bytes(b"not a readout")
    monkeypatch.setattr(decode, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(decode, "META_PATH", tmp_path / "readout.json")
    monkeypatch.setattr(decode, "READOUT_PATH", tmp_path / "readout.npz")
    class FakeReadout:
        cv_score = 0.5

        def save(self, path):
            Path(path).write_bytes(b"fresh")

    sentinel = FakeReadout()
    monkeypatch.setattr(decode, "calibrate", lambda brain, trials, seed: (sentinel, 1.5))
    brain = types.SimpleNamespace(dt=0.02)
    readout, rest = decode.calibrate_cached(brain)
    assert readout is sentinel and rest == 1.5
    # the fresh calibration overwrote the unreadable cache
    assert json.loads((tmp_path / "readout.json").read_text())["rest"] == 1.5


def test_corrupt_meta_recalibrates(tmp_path, monkeypatch):
    _run(tmp_path, monkeypatch, "{not json")


def test_meta_without_rest_recalibrates(tmp_path, monkeypatch):
    decode = _load_decode()
    fp = json.loads(json.dumps(decode.fingerprint(0.02, decode.CALIBRATION_TRIALS, 7)))
    _run(tmp_path, monkeypatch, json.dumps({"fingerprint": fp, "cv_score": 0.5}))
