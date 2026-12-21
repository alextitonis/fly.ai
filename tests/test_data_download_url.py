"""download() puts the file name in the URL path, before any query string.

A signed mirror URL (FLYBRAIN_DATA_URL with ?token=...) used to become
".../brain?token=.../brain.npz": the file name landed inside the query, so
the server was asked for the base path and the checksum never matched.
"""
import hashlib

from flybrain import data as data_mod


class _Response:
    headers = {}

    def __init__(self, payload):
        self._chunks = [payload, b""]

    def read(self, _size):
        return self._chunks.pop(0)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_download_url_query_stays_after_the_file_name(tmp_path, monkeypatch):
    payload = b"the real brain bytes"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(payload).hexdigest()})
    requested = []

    def fake_urlopen(url):
        requested.append(url)
        return _Response(payload)

    monkeypatch.setattr(data_mod.urllib.request, "urlopen", fake_urlopen)
    target = tmp_path / "data"

    data_mod.download(target, url=" https://mirror.example/brain/?token=abc ")

    assert requested == ["https://mirror.example/brain/brain.npz?token=abc"]
    assert (target / "brain.npz").read_bytes() == payload
