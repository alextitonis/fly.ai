"""A torn or hand-edited radio/model/readout.json is a cache miss, not a crash.

radio/decode.py imports flytalk/flybrain at module level; stub those so the
cache logic can be exercised without the connectome download.
"""
import importlib.util
import json
import sys
import types
from pathlib import Path


def _load_decode(monkeypatch):
    flybrain = types.ModuleType("flybrain")
    reservoir = types.ModuleType("flybrain.reservoir")

    class Readout:
        @staticmethod
        def load(path):
            return "cached-readout"

    reservoir.Readout = Readout
    flybrain.reservoir = reservoir
    flytalk = types.ModuleType("flytalk")
    flytalk.BIN_S = 0.1
    flytalk.CONTEXTS = {}
    flytalk.NAMES = ["a"]
    flytalk.sound_of = flytalk.speak = flytalk.windows = lambda *a, **k: None
    for name, module in [("flybrain", flybrain), ("flybrain.reservoir", reservoir),
                         ("flytalk", flytalk)]:
        monkeypatch.setitem(sys.modules, name, module)
    path = Path(__file__).resolve().parent.parent / "radio" / "decode.py"
    spec = importlib.util.spec_from_file_location("radio_decode", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Brain:
    dt = 0.02


class _Fresh:
    cv_score = 0.5

    def save(self, path):
        Path(path).write_bytes(b"y")


def _setup(monkeypatch, tmp_path, meta_text):
    decode = _load_decode(monkeypatch)
    monkeypatch.setattr(decode, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(decode, "META_PATH", tmp_path / "readout.json")
    monkeypatch.setattr(decode, "READOUT_PATH", tmp_path / "readout.npz")
    decode.READOUT_PATH.write_bytes(b"x")
    decode.META_PATH.write_text(meta_text)
    monkeypatch.setattr(decode, "calibrate", lambda brain, trials=8, seed=7: (_Fresh(), 1.5))
    return decode


def test_torn_cache_metadata_recalibrates(monkeypatch, tmp_path):
    decode = _setup(monkeypatch, tmp_path, '{"fingerprint":')
    readout, rest = decode.calibrate_cached(_Brain())
    assert isinstance(readout, _Fresh)
    assert rest == 1.5


def test_non_object_cache_metadata_recalibrates(monkeypatch, tmp_path):
    decode = _setup(monkeypatch, tmp_path, "[]")
    readout, rest = decode.calibrate_cached(_Brain())
    assert isinstance(readout, _Fresh)
    assert rest == 1.5


def test_cache_metadata_missing_fields_recalibrates(monkeypatch, tmp_path):
    decode = _load_decode(monkeypatch)
    fingerprint = json.loads(json.dumps(decode.fingerprint(_Brain.dt, 8, 7)))
    decode = _setup(monkeypatch, tmp_path, json.dumps({"fingerprint": fingerprint}))
    readout, rest = decode.calibrate_cached(_Brain())
    assert isinstance(readout, _Fresh)
    assert rest == 1.5
