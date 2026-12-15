"""Concurrent `flybrain build` downloads of the MaleCNS tables (flybrain/build.py).

Two builds into the same data folder must not share one `.part` file: the
build that publishes first moves the shared partial away, and the other
build then dies moving a file that no longer exists (or overwrites the
published table with its own half-written copy). This is the same isolation
flybrain/data.py already has for the prebuilt brain files.
"""
from pathlib import Path

import pytest

pytest.importorskip("pyarrow")   # flybrain.build needs the [build] extra

from flybrain import build as build_mod


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "SOURCES", {"table.feather": "https://example.invalid/table.feather"})
    raw = tmp_path / "raw"
    return b"the real table bytes", raw


def test_build_download_survives_another_build_publishing_first(tmp_path, monkeypatch):
    good, raw = _setup(tmp_path, monkeypatch)
    calls = 0

    def urlretrieve(url, filename, reporthook=None):
        nonlocal calls
        calls += 1
        Path(filename).write_bytes(good)
        if calls == 1:
            # A second build into the same folder runs to completion and
            # publishes the table while the first is still in urlretrieve.
            build_mod.download_all(raw)
        return str(filename), None

    monkeypatch.setattr(build_mod.urllib.request, "urlretrieve", urlretrieve)
    build_mod.download_all(raw)

    assert (raw / "table.feather").read_bytes() == good
    assert sorted(p.name for p in raw.iterdir()) == ["table.feather"]


def test_build_download_failure_leaves_no_partial(tmp_path, monkeypatch):
    _, raw = _setup(tmp_path, monkeypatch)

    def urlretrieve(url, filename, reporthook=None):
        Path(filename).write_bytes(b"half a table")
        raise OSError("connection dropped")

    monkeypatch.setattr(build_mod.urllib.request, "urlretrieve", urlretrieve)
    with pytest.raises(OSError, match="connection dropped"):
        build_mod.download_all(raw)

    assert list(raw.iterdir()) == []
