"""Existing brain files are kept, never auto-replaced (flybrain/data.py).

A locally built .npz never matches the pinned release sha256 (zip entries carry
the build time), so a mismatch must warn, not overwrite.
"""
import hashlib
import http.client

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


class _FakeResponse:
    """A urlopen stand-in: fixed headers, scripted read() chunks."""

    def __init__(self, headers, chunks):
        self.headers = headers
        self._chunks = list(chunks)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _size):
        if not self._chunks:
            return b""
        chunk = self._chunks.pop(0)
        if isinstance(chunk, Exception):
            raise chunk
        return chunk


def _serve(monkeypatch, response):
    monkeypatch.setattr(data_mod.urllib.request, "urlopen", lambda url: response)


def test_has_data_does_not_count_a_directory_named_like_a_brain_file(tmp_path, monkeypatch):
    _, _, target = _setup(tmp_path, monkeypatch, b"a local build")
    (target / "brain.npz").unlink()
    (target / "brain.npz").mkdir()

    assert not data_mod.has_data(target)


def test_download_with_a_directory_in_the_way_fails_as_a_download_error(tmp_path, monkeypatch):
    _, source, target = _setup(tmp_path, monkeypatch, b"a local build")
    (target / "brain.npz").unlink()
    (target / "brain.npz").mkdir()

    # Not an IsADirectoryError escaping raw from _sha256: a directory is not
    # an existing brain file to keep, and publishing over it cannot succeed.
    with pytest.raises(RuntimeError, match="could not download"):
        data_mod.download(target, url=source.as_uri())


def test_download_ignores_a_malformed_content_length(tmp_path, monkeypatch):
    good, _, target = _setup(tmp_path, monkeypatch, b"a local build")
    _serve(monkeypatch, _FakeResponse({"Content-Length": "not-a-number"}, [good]))

    data_mod.download(target, url="https://example.invalid/brain-v1", force=True)

    assert (target / "brain.npz").read_bytes() == good


def test_download_turns_a_truncated_body_into_a_download_error(tmp_path, monkeypatch):
    _, _, target = _setup(tmp_path, monkeypatch, b"a local build")
    _serve(monkeypatch, _FakeResponse(
        {"Content-Length": "100"},
        [b"partial", http.client.IncompleteRead(b"partial", 93)],
    ))

    with pytest.raises(RuntimeError, match="could not download"):
        data_mod.download(target, url="https://example.invalid/brain-v1", force=True)

    # The failed download leaves the existing file and no .part behind.
    assert (target / "brain.npz").read_bytes() == b"a local build"
    assert sorted(p.name for p in target.iterdir()) == ["brain.npz"]
