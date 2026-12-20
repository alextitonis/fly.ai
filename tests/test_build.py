"""flybrain.build: a blank data path is the default, not the current directory."""
from pathlib import Path

import pytest

pytest.importorskip("pyarrow")   # build is the flybrain[build] extra

from flybrain import build as build_mod


def test_blank_build_data_path_is_the_default_not_cwd(tmp_path, monkeypatch):
    # Path("") is ".": build("") used to download the ~1.1 GB MaleCNS tables
    # into ./raw and write brain.npz/weights.npz into the current directory,
    # where a blank $FLY_DATA (or --data, via the CLI) means the default.
    seen = {}

    def stop(raw):
        seen["raw"] = raw
        raise RuntimeError("stop after the download target is chosen")

    monkeypatch.setattr(build_mod, "DATA", tmp_path / "fly-data")
    monkeypatch.setattr(build_mod, "download_all", stop)
    with pytest.raises(RuntimeError, match="stop after"):
        build_mod.build("  ")
    assert seen["raw"] == tmp_path / "fly-data" / "raw"
