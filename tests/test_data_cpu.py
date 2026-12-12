"""pytest tests/test_data_cpu.py -- flybrain.data download failure handling."""
import hashlib

import pytest

from flybrain import data as data_mod


class _Response:
    def __init__(self, body, headers):
        self._body = body
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _size):
        body, self._body = self._body, b""
        return body


def test_download_with_malformed_content_length_is_a_download_failure(tmp_path, monkeypatch):
    body = b"brain-bytes"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(body).hexdigest()})
    monkeypatch.setattr(
        data_mod.urllib.request, "urlopen",
        lambda _url: _Response(body, {"Content-Length": "not-a-number"}))

    # ensure_data only translates RuntimeError into its build-it-yourself
    # guidance, so a bad header must surface as a download failure, not a
    # bare ValueError from int().
    with pytest.raises(RuntimeError, match="could not download brain.npz"):
        data_mod.download(tmp_path, url="https://example.invalid/release")
    assert list(tmp_path.iterdir()) == []
