"""has_data, download, and `flybrain info` reject directories and re-fetch empty 0-byte files."""
import hashlib

import pytest

from flybrain import __main__ as cli_mod
from flybrain import data as data_mod


def test_has_data_and_download_reject_directory_collision(tmp_path, monkeypatch, capsys):
    good = b"valid brain archive"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(good).hexdigest()})
    monkeypatch.setattr(cli_mod, "FILES", data_mod.FILES)

    target = tmp_path / "data"
    (target / "brain.npz").mkdir(parents=True)

    assert data_mod.has_data(target) is False
    with pytest.raises(RuntimeError, match="not a file"):
        data_mod.download(target, url=(tmp_path / "unused").as_uri())
    with pytest.raises(RuntimeError, match="not a file"):
        data_mod.download(target, url=(tmp_path / "unused").as_uri(), force=True)

    cli_mod.main(["info", "--data", str(target)])
    out = capsys.readouterr().out
    assert "brain.npz: missing" in out


def test_has_data_and_download_refetch_truncated_zero_byte_file(tmp_path, monkeypatch):
    good = b"valid brain archive"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(good).hexdigest()})

    source = tmp_path / "source"
    source.mkdir()
    (source / "brain.npz").write_bytes(good)

    target = tmp_path / "data"
    target.mkdir()
    (target / "brain.npz").write_bytes(b"")

    assert data_mod.has_data(target) is False
    data_mod.download(target, url=source.as_uri(), force=False)
    assert (target / "brain.npz").read_bytes() == good
    assert data_mod.has_data(target) is True
