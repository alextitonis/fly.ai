"""flybrain.build path handling (the build itself needs the MaleCNS tables)."""
from pathlib import Path

import pytest

pytest.importorskip("pyarrow")
pytest.importorskip("scipy")

from flybrain import build as build_mod


def test_build_tilde_data_folder_means_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    seen = {}

    def fake_download_all(raw):
        seen["raw"] = raw
        raise RuntimeError("stop before the real download")

    monkeypatch.setattr(build_mod, "download_all", fake_download_all)
    with pytest.raises(RuntimeError, match="stop before"):
        build_mod.build("~/fly-data")
    assert seen["raw"] == tmp_path / "fly-data" / "raw"
    assert Path("~/fly-data").expanduser() == tmp_path / "fly-data"
