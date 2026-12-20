"""Existing brain files are kept, never auto-replaced (flybrain/data.py).

A locally built .npz never matches the pinned release sha256 (zip entries carry
the build time), so a mismatch must warn, not overwrite.
"""
import hashlib
import importlib
from pathlib import Path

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


def test_tilde_data_folder_means_home_not_a_literal_tilde_folder(tmp_path, monkeypatch):
    # FLY_DATA=~/fly-data in an env file (no shell to expand it) used to make
    # a literal "~" folder under the cwd and download the brain into it.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FLY_DATA", "~/fly-data")
    try:
        reloaded = importlib.reload(data_mod)
        assert reloaded.DATA == tmp_path / "fly-data"
    finally:
        monkeypatch.delenv("FLY_DATA", raising=False)
        importlib.reload(data_mod)

    brain = tmp_path / "brain"
    brain.mkdir()
    for name in data_mod.FILES:
        (brain / name).write_bytes(b"x")
    assert data_mod.has_data("~/brain")
    assert data_mod.ensure_data("~/brain") == brain
