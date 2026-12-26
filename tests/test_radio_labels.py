"""A saved caption model's output columns must still name the same contexts."""
import json
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def radio(tmp_path, monkeypatch):
    # The command-line scripts add their own import paths.
    monkeypatch.setattr(sys, "path", sys.path.copy())
    from radio import export_web

    decode = export_web.decode
    # Exercise the shipped legacy cache, with all writes confined to tmp_path.
    meta = json.loads(decode.META_PATH.read_text())
    meta["fingerprint"].pop("names", None)
    monkeypatch.setattr(decode, "META_PATH", tmp_path / "readout.json")
    monkeypatch.setattr(decode, "MODEL_DIR", tmp_path)
    model = decode.READOUT_PATH.read_bytes()
    monkeypatch.setattr(decode, "READOUT_PATH", tmp_path / "readout.npz")
    decode.READOUT_PATH.write_bytes(model)
    decode.META_PATH.write_text(json.dumps(meta))
    monkeypatch.setattr(export_web, "OUT", tmp_path / "radio.json")
    return export_web


def test_matching_legacy_cache_still_loads_and_exports(radio):
    decode = radio.decode
    meta = json.loads(decode.META_PATH.read_text())
    _, rest = decode.calibrate_cached(SimpleNamespace(dt=0.02))
    assert rest == meta["rest"]
    radio.main()
    assert json.loads(radio.OUT.read_text())["names"] == list(meta["fingerprint"]["contexts"])


def test_reordered_contexts_recalibrate_once(radio, monkeypatch):
    decode = radio.decode
    names = list(reversed(decode.NAMES))
    monkeypatch.setattr(decode, "NAMES", names)
    monkeypatch.setattr(decode, "CONTEXTS", {name: decode.CONTEXTS[name] for name in names})
    calls = []

    def calibrate(brain, trials, seed):
        calls.append((trials, seed))
        return decode.Readout.load(decode.READOUT_PATH), 2.0

    monkeypatch.setattr(decode, "calibrate", calibrate)
    for _ in range(2):
        _, rest = decode.calibrate_cached(SimpleNamespace(dt=0.02))
        assert rest == 2.0
    assert calls == [(8, 7)]
    assert json.loads(decode.META_PATH.read_text())["fingerprint"]["names"] == names


@pytest.mark.parametrize("change", ["legacy_order", "names", "stimulus"])
def test_export_refuses_stale_contexts_before_writing(radio, change):
    meta = json.loads(radio.decode.META_PATH.read_text())
    fp = meta["fingerprint"]
    if change == "legacy_order":
        fp["contexts"] = dict(reversed(fp["contexts"].items()))
    elif change == "names":
        fp["names"] = list(reversed(radio.NAMES))
    else:
        fp["contexts"]["mate"][0][1] = 0.1
    radio.decode.META_PATH.write_text(json.dumps(meta))
    radio.OUT.write_text("previous export")
    with pytest.raises(SystemExit, match="decode.py --cache"):
        radio.main()
    assert radio.OUT.read_text() == "previous export"


def test_explicit_names_survive_sorted_json_keys(radio):
    meta = json.loads(radio.decode.META_PATH.read_text())
    meta["fingerprint"]["names"] = radio.NAMES
    radio.decode.META_PATH.write_text(json.dumps(meta, sort_keys=True))
    radio.main()
    assert json.loads(radio.OUT.read_text())["names"] == radio.NAMES
