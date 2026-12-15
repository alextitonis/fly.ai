"""radio/export_web.py: the caption readout is fitted on BIN_S-binned loudness
(radio/decode.py bin_envelope), so at a brain step finer than BIN_S its feature
count is the number of bins in the caption window, not the number of steps.
The export check must compare against bins, or a readout calibrated at e.g.
dt=0.002 (500 steps -> 50 bins of 20 ms) is refused as mismatched."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_export_web():
    spec = importlib.util.spec_from_file_location("radio_export_web", ROOT / "radio" / "export_web.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _setup(tmp_path, monkeypatch, dt, features):
    mod = _load_export_web()
    meta = tmp_path / "readout.json"
    readout = tmp_path / "readout.npz"
    out = tmp_path / "radio.json"
    meta.write_text(json.dumps({
        "fingerprint": {"dt": dt}, "rest": 0.5, "cv_score": 0.9, "trained_at": "t",
    }))
    np.savez(readout, mu=np.zeros(features), P=np.zeros((features, 5)),
             sd=np.ones(5), w=np.zeros((4, 5)), b=np.zeros(4))
    monkeypatch.setattr(mod.decode, "META_PATH", meta)
    monkeypatch.setattr(mod.decode, "READOUT_PATH", readout)
    monkeypatch.setattr(mod, "OUT", out)
    return mod, out


def test_export_accepts_a_readout_calibrated_at_a_finer_step(tmp_path, monkeypatch):
    # dt=0.002: the 1 s caption window is 500 steps, binned at BIN_S=0.020
    # into 50 features -- exactly what calibrate() fits the readout on.
    mod, out = _setup(tmp_path, monkeypatch, dt=0.002, features=50)

    mod.main()

    exported = json.loads(out.read_text())
    assert exported["dt"] == 0.002
    assert exported["caption_steps"] == 500
    assert len(exported["readout"]["P"]) == 50


def test_export_still_refuses_a_readout_with_the_wrong_feature_count(tmp_path, monkeypatch):
    mod, out = _setup(tmp_path, monkeypatch, dt=0.002, features=500)

    with pytest.raises(SystemExit, match="50"):
        mod.main()
    assert not out.exists()
