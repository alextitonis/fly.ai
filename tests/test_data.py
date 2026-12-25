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


def test_download_all_refuses_a_directory_named_like_a_source(tmp_path, monkeypatch):
    pytest.importorskip("pyarrow")
    from flybrain import build as build_mod

    monkeypatch.setattr(build_mod, "SOURCES", {"table.feather": "https://example.invalid/table.feather"})
    raw = tmp_path / "raw"
    (raw / "table.feather").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="not a file"):
        build_mod.download_all(raw)


def test_failed_download_leaves_the_existing_pair_untouched(tmp_path, monkeypatch):
    # brain.npz verifies, weights.npz does not: publishing the first file
    # before fetching the second would leave a mixed pair from two releases.
    good_brain = b"the new brain bytes"
    monkeypatch.setattr(data_mod, "FILES", {
        "brain.npz": hashlib.sha256(good_brain).hexdigest(),
        "weights.npz": hashlib.sha256(b"the new weights bytes").hexdigest(),
    })
    source = tmp_path / "source"
    source.mkdir()
    (source / "brain.npz").write_bytes(good_brain)
    (source / "weights.npz").write_bytes(b"corrupt weights")
    target = tmp_path / "data"
    target.mkdir()
    (target / "brain.npz").write_bytes(b"the old brain")
    (target / "weights.npz").write_bytes(b"the old weights")

    with pytest.raises(RuntimeError, match="wrong checksum"):
        data_mod.download(target, url=source.as_uri(), force=True)

    assert (target / "brain.npz").read_bytes() == b"the old brain"
    assert (target / "weights.npz").read_bytes() == b"the old weights"
    assert sorted(p.name for p in target.iterdir()) == ["brain.npz", "weights.npz"]
