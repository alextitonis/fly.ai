"""Existing brain files are kept, never auto-replaced (flybrain/data.py).

A locally built .npz never matches the pinned release sha256 (zip entries carry
the build time), so a mismatch must warn, not overwrite.
"""
import hashlib
import importlib
import io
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

    def fake_urlopen(url, timeout=None):
        response = io.BytesIO(b"the real table")
        response.headers = {"Content-Length": "14"}
        return response

    monkeypatch.setattr(build_mod.urllib.request, "urlopen", fake_urlopen)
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


def test_tilde_data_folder_means_home_not_a_literal_tilde_folder(tmp_path, monkeypatch):
    # FLY_DATA from Docker Compose / systemd / CI YAML, or a quoted --data
    # "~/fly-data", arrives unexpanded: it must resolve under $HOME, not as a
    # literal "~" folder under the cwd (which misses the real brain files and
    # re-downloads ~260 MB there).
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))   # Windows' home
    monkeypatch.setenv("FLY_DATA", "~/fly-data")
    try:
        reloaded = importlib.reload(data_mod)
        assert reloaded.DATA == tmp_path / "fly-data"
    finally:
        monkeypatch.delenv("FLY_DATA", raising=False)
        monkeypatch.undo()
        importlib.reload(data_mod)   # DATA back to the real home for later tests
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("USERPROFILE", str(tmp_path))

    target = tmp_path / "fly-data"
    target.mkdir()
    for name in data_mod.FILES:
        (target / name).write_bytes(b"x")
    assert data_mod.has_data("~/fly-data")
    assert data_mod.ensure_data("~/fly-data") == target


def test_download_refuses_bytes_that_fail_the_pinned_checksum(tmp_path, monkeypatch):
    # The sha256 pin is the only thing between a corrupt/mirrored download
    # and the brain FlyBrain loads: mismatched bytes must raise, install
    # nothing, leave no .part behind, and (under force) keep the file that
    # was already there.
    good, source, target = _setup(tmp_path, monkeypatch, b"a local build")
    (source / "brain.npz").write_bytes(b"corrupt download bytes")
    (target / "brain.npz").unlink()
    with pytest.raises(RuntimeError, match="wrong checksum"):
        data_mod.download(target, url=source.as_uri())
    assert sorted(p.name for p in target.iterdir()) == []

    (target / "brain.npz").write_bytes(b"a local build")
    with pytest.raises(RuntimeError, match="wrong checksum"):
        data_mod.download(target, url=source.as_uri(), force=True)
    assert (target / "brain.npz").read_bytes() == b"a local build"
    assert sorted(p.name for p in target.iterdir()) == ["brain.npz"]


def test_download_sets_a_timeout_so_a_stalled_connection_fails(tmp_path, monkeypatch):
    # Without a timeout, a connection that stalls mid-body hangs the first
    # FlyBrain() forever: no error, no progress, no way to tell it apart
    # from a slow download. The timeout must reach urlopen.
    good, source, target = _setup(tmp_path, monkeypatch, b"a local build")
    seen = {}

    class FakeResponse:
        headers = {"Content-Length": str(len(good))}
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def read(self, n=-1):
            chunk, self._rest = getattr(self, "_rest", good), b""
            return chunk

    def fake_urlopen(url, timeout=None):
        seen["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(data_mod.urllib.request, "urlopen", fake_urlopen)
    data_mod.download(target, url="https://example.invalid/brain", force=True)
    assert seen["timeout"] is not None and seen["timeout"] > 0
    assert (target / "brain.npz").read_bytes() == good
