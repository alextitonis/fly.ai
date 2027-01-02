"""A failed MaleCNS source fetch leaves no .part file behind (flybrain/build.py).

download_all fetches ~1.1 GB of tables into <data>/raw. When urlretrieve
failed partway (connection reset, Ctrl-C), the partial file stayed in raw/
forever, taking the disk the next build then downloads over anyway.
"""
from pathlib import Path

import pytest

pytest.importorskip("pyarrow")   # build is the flybrain[build] extra
pytest.importorskip("pandas")

from flybrain import build as build_mod


def test_failed_source_fetch_removes_its_part_file(tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "SOURCES",
                        {"table.feather": "https://example.invalid/table.feather"})

    def failing_urlretrieve(url, partial, progress=None):
        Path(partial).write_bytes(b"half a table")
        raise OSError("connection reset")

    monkeypatch.setattr(build_mod.urllib.request, "urlretrieve", failing_urlretrieve)
    with pytest.raises(OSError, match="connection reset"):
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
