"""A failed MaleCNS source fetch leaves no .part file behind (flybrain/build.py).

download_all fetches ~1.1 GB of tables into <data>/raw. When a fetch
fails partway (connection reset, Ctrl-C), the partial file stayed in raw/
forever, taking the disk the next build then downloads over anyway.
"""
import pytest

pytest.importorskip("pyarrow")   # build is the flybrain[build] extra
pytest.importorskip("pandas")

from flybrain import build as build_mod


class _Response:
    """A urlopen response serving `chunks`, then optionally failing."""

    def __init__(self, chunks, fail=False):
        self.headers = {"Content-Length": str(sum(len(c) for c in chunks))}
        self._chunks = iter(chunks)
        self._fail = fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _size=-1):
        chunk = next(self._chunks, b"")
        if not chunk and self._fail:
            raise OSError("connection reset")
        return chunk


def test_failed_source_fetch_removes_its_part_file(tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "SOURCES",
                        {"table.feather": "https://example.invalid/table.feather"})
    seen = {}

    def failing_urlopen(url, timeout=None):
        seen["timeout"] = timeout
        return _Response([b"half a table"], fail=True)

    monkeypatch.setattr(build_mod.urllib.request, "urlopen", failing_urlopen)
    with pytest.raises(OSError, match="connection reset"):
        build_mod.download_all(tmp_path / "raw")
    assert list((tmp_path / "raw").iterdir()) == []
    # a stalled connection must time out, not block the build forever:
    # urlretrieve takes no timeout, so the fetch goes through urlopen
    assert seen["timeout"] and seen["timeout"] > 0


def test_source_fetch_installs_the_downloaded_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "SOURCES",
                        {"table.feather": "https://example.invalid/table.feather"})
    monkeypatch.setattr(build_mod.urllib.request, "urlopen",
                        lambda url, timeout=None: _Response([b"whole ", b"table"]))
    build_mod.download_all(tmp_path / "raw")
    assert (tmp_path / "raw" / "table.feather").read_bytes() == b"whole table"


def test_a_connection_that_ends_early_is_not_kept_as_a_complete_table(tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "SOURCES",
                        {"table.feather": "https://example.invalid/table.feather"})

    def short(url, timeout=None):
        r = _Response([b"half a table"])
        r.headers = {"Content-Length": "1000"}
        return r

    monkeypatch.setattr(build_mod.urllib.request, "urlopen", short)
    with pytest.raises(OSError, match="12 of 1,000 bytes"):
        build_mod.download_all(tmp_path / "raw")
    assert list((tmp_path / "raw").iterdir()) == []


def test_build_import_fails_fast_without_pandas():
    # build.py only reaches pandas through feather's to_pandas(), after
    # download_all has fetched ~1.1 GB. The CLI catches ImportError from
    # importing build to say "building needs pandas and pyarrow" up front,
    # so the import itself must fail when pandas is missing.
    import subprocess
    import sys

    code = "import sys; sys.modules['pandas'] = None; import flybrain.build"
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert proc.returncode != 0
    assert "pandas" in proc.stderr
