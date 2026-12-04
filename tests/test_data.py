"""Corrupt brain files are replaced, not kept forever (flybrain/data.py)."""
import hashlib

from flybrain import data as data_mod


def test_download_replaces_a_corrupt_existing_file(tmp_path, monkeypatch):
    good = b"the real brain bytes"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(good).hexdigest()})
    source = tmp_path / "source"
    source.mkdir()
    (source / "brain.npz").write_bytes(good)
    target = tmp_path / "data"
    target.mkdir()
    (target / "brain.npz").write_bytes(b"truncated junk")

    data_mod.download(target, url=source.as_uri())

    assert (target / "brain.npz").read_bytes() == good


def test_ensure_data_repairs_a_corrupt_existing_file(tmp_path, monkeypatch):
    good = b"the real brain bytes"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(good).hexdigest()})
    monkeypatch.setattr(data_mod, "RELEASE_URL", (tmp_path / "source").as_uri())
    source = tmp_path / "source"
    source.mkdir()
    (source / "brain.npz").write_bytes(good)
    target = tmp_path / "data"
    target.mkdir()
    (target / "brain.npz").write_bytes(b"truncated junk")

    assert data_mod.ensure_data(target) == target
    assert (target / "brain.npz").read_bytes() == good
