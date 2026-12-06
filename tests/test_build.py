"""flybrain build: two builds downloading the same table must not crash.

download_all wrote every table to one fixed `<name>.part` path, so a second
build finishing after the first wrote its .part file but before it moved the
file into place left the first with nothing to move (FileNotFoundError). The
same race #179 fixed in data.py, in this module's own downloader.
"""
from pathlib import Path
import urllib.request

from flybrain import build as build_mod


def _fake_retrieve(url, filename, reporthook=None):
    Path(filename).write_bytes(b"the real feather bytes")
    return filename, None


def test_download_all_survives_another_build_publishing_first(tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "SOURCES", {"a.feather": "https://example.invalid/a.feather"})
    monkeypatch.setattr(urllib.request, "urlretrieve", _fake_retrieve)
    raw = tmp_path / "raw"
    original_replace = type(raw).replace
    first_publish = True

    def replace_after_other_build(partial, destination):
        nonlocal first_publish
        if first_publish:
            first_publish = False
            # Finish a second build after the first wrote its download,
            # but before it has moved the file into place.
            build_mod.download_all(raw)
        return original_replace(partial, destination)

    monkeypatch.setattr(type(raw), "replace", replace_after_other_build)
    build_mod.download_all(raw)

    assert (raw / "a.feather").read_bytes() == b"the real feather bytes"
    assert sorted(p.name for p in raw.iterdir()) == ["a.feather"]
