"""Existing brain files are kept, never auto-replaced (flybrain/data.py).

A locally built .npz never matches the pinned release sha256 (zip entries carry
the build time), so a mismatch must warn, not overwrite.
"""
import hashlib
import importlib
from pathlib import Path

import pytest

from flybrain import data as data_mod


def _setup(tmp_path, monkeypatch, existing):
    good = b"the real brain bytes"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(good).hexdigest()})
    source = tmp_path / "source"
    source.mkdir()
    (source / "brain.npz").write_bytes(good)
    target = tmp_path / "data"
    target.mkdir()
    (target / "brain.npz").write_bytes(existing)
    return good, source, target


def test_download_keeps_a_differing_existing_file_and_warns(tmp_path, monkeypatch, capsys):
    _, source, target = _setup(tmp_path, monkeypatch, b"a local build")

    data_mod.download(target, url=source.as_uri())

    assert (target / "brain.npz").read_bytes() == b"a local build"
    assert "differs from the prebuilt release; keeping it" in capsys.readouterr().err


def test_download_force_replaces_a_differing_existing_file(tmp_path, monkeypatch):
    good, source, target = _setup(tmp_path, monkeypatch, b"a local build")

    data_mod.download(target, url=source.as_uri(), force=True)

    assert (target / "brain.npz").read_bytes() == good


def test_ensure_data_keeps_existing_files_without_downloading(tmp_path, monkeypatch):
    _, _, target = _setup(tmp_path, monkeypatch, b"a local build")
    monkeypatch.setattr(data_mod, "RELEASE_URL", (tmp_path / "missing").as_uri())

    assert data_mod.ensure_data(target) == target
    assert (target / "brain.npz").read_bytes() == b"a local build"


def test_download_survives_another_download_publishing_first(tmp_path, monkeypatch):
    good, source, target = _setup(tmp_path, monkeypatch, b"a local build")
    original_replace = type(target).replace
    first_publish = True

    def replace_after_other_download(partial, destination):
        nonlocal first_publish
        if first_publish:
            first_publish = False
            # Finish a second download after the first verified its checksum,
            # but before it has moved the verified file into place.
            data_mod.download(target, url=source.as_uri(), force=True)
        return original_replace(partial, destination)

    monkeypatch.setattr(type(target), "replace", replace_after_other_download)
    data_mod.download(target, url=source.as_uri(), force=True)

    assert (target / "brain.npz").read_bytes() == good
    assert sorted(p.name for p in target.iterdir()) == ["brain.npz"]


def test_blank_fly_data_env_falls_back_to_home(monkeypatch):
    monkeypatch.setenv("FLY_DATA", "  ")
    try:
        reloaded = importlib.reload(data_mod)
        assert reloaded.DATA == Path.home() / "fly-data"
    finally:
        monkeypatch.delenv("FLY_DATA", raising=False)
        importlib.reload(data_mod)


def test_download_all_refetches_a_zero_byte_source(tmp_path, monkeypatch):
    pytest.importorskip("pyarrow")
    from flybrain import build as build_mod

    monkeypatch.setattr(build_mod, "SOURCES", {"table.feather": "https://example.invalid/table.feather"})
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "table.feather").write_bytes(b"")          # truncated earlier fetch

    def fake_urlretrieve(url, partial, progress=None):
        Path(partial).write_bytes(b"the real table")

    monkeypatch.setattr(build_mod.urllib.request, "urlretrieve", fake_urlretrieve)
    build_mod.download_all(raw)
    assert (raw / "table.feather").read_bytes() == b"the real table"


def test_download_all_refetches_a_partial_nonzero_source(tmp_path, monkeypatch):
    # An interrupted manual download/copy leaves a non-zero prefix, not a
    # zero-byte file: build() used to keep it for ever and crash parsing it
    # on every rerun, instead of recovering like it does for zero bytes.
    pa = pytest.importorskip("pyarrow")
    import pyarrow.feather as feather
    import zipfile

    from flybrain import build as build_mod

    raw = tmp_path / "raw"
    raw.mkdir()
    whole = tmp_path / "whole.feather"
    feather.write_table(pa.table({"a": [1, 2, 3]}), whole)
    (raw / "table.feather").write_bytes(whole.read_bytes()[: len(whole.read_bytes()) // 2])
    with zipfile.ZipFile(raw / "optic-columns.xlsx", "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst/>")
    xlsx = (raw / "optic-columns.xlsx").read_bytes()
    (raw / "optic-columns.xlsx").write_bytes(xlsx[: len(xlsx) // 2])

    monkeypatch.setattr(build_mod, "SOURCES", {
        "table.feather": "https://example.invalid/table.feather",
        "optic-columns.xlsx": "https://example.invalid/optic-columns.xlsx",
    })
    fetched = []

    def fake_urlretrieve(url, partial, progress=None):
        fetched.append(url)
        Path(partial).write_bytes(b"the real file")

    monkeypatch.setattr(build_mod.urllib.request, "urlretrieve", fake_urlretrieve)
    build_mod.download_all(raw)
    assert len(fetched) == 2
    assert (raw / "table.feather").read_bytes() == b"the real file"
    assert (raw / "optic-columns.xlsx").read_bytes() == b"the real file"


def test_download_all_keeps_an_intact_source(tmp_path, monkeypatch):
    # The intact check must not turn every build into a 1.1 GB re-download.
    pa = pytest.importorskip("pyarrow")
    import pyarrow.feather as feather
    import zipfile

    from flybrain import build as build_mod

    raw = tmp_path / "raw"
    raw.mkdir()
    feather.write_table(pa.table({"a": [1]}), raw / "table.feather")
    with zipfile.ZipFile(raw / "optic-columns.xlsx", "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst/>")

    monkeypatch.setattr(build_mod, "SOURCES", {
        "table.feather": "https://example.invalid/table.feather",
        "optic-columns.xlsx": "https://example.invalid/optic-columns.xlsx",
    })

    def forbidden_urlretrieve(url, partial, progress=None):
        raise AssertionError(f"intact source refetched: {url}")

    monkeypatch.setattr(build_mod.urllib.request, "urlretrieve", forbidden_urlretrieve)
    build_mod.download_all(raw)


def test_download_all_refuses_a_directory_named_like_a_source(tmp_path, monkeypatch):
    pytest.importorskip("pyarrow")
    from flybrain import build as build_mod

    monkeypatch.setattr(build_mod, "SOURCES", {"table.feather": "https://example.invalid/table.feather"})
    raw = tmp_path / "raw"
    (raw / "table.feather").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="not a file"):
        build_mod.download_all(raw)
