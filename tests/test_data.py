"""Existing brain files are kept, never auto-replaced (flybrain/data.py).

A locally built .npz never matches the pinned release sha256 (zip entries carry
the build time), so a mismatch must warn, not overwrite.
"""
import hashlib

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


def test_download_malformed_url_raises_runtime_error(tmp_path):
    # urlopen rejects a malformed URL with a bare ValueError ("unknown url
    # type") before any socket is opened; download() promises RuntimeError
    # for every failure, and ensure_data() only catches RuntimeError.
    with pytest.raises(RuntimeError, match="could not download brain.npz"):
        data_mod.download(tmp_path / "data", url="not a url")


def test_ensure_data_malformed_url_gives_friendly_error(tmp_path, monkeypatch):
    # NOTE: patching RELEASE_URL alone does nothing — download() binds it as
    # a default at import — so force the bad URL through a wrapper instead.
    # No network is touched: urlopen rejects the malformed URL immediately.
    orig = data_mod.download
    monkeypatch.setattr(data_mod, "download", lambda data, **kw: orig(data, url="not a url"))
    with pytest.raises(FileNotFoundError, match="Build them from the MaleCNS release"):
        data_mod.ensure_data(tmp_path / "data")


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
