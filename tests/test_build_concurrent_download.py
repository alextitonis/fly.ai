"""Two flybrain builds can fetch the same missing raw table at once."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("pyarrow")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flybrain import build


@pytest.mark.parametrize("second_fails", [False, True])
def test_overlapping_downloads_do_not_remove_each_others_table(tmp_path, monkeypatch, second_fails):
    monkeypatch.setattr(build, "SOURCES", {"table.feather": "https://example.invalid/table.feather"})
    raw = tmp_path / "raw"
    calls = []

    def retrieve(url, partial, progress):
        calls.append(partial)
        if len(calls) == 2 and second_fails:
            Path(partial).write_bytes(b"incomplete")
            raise OSError("connection reset")
        Path(partial).write_bytes(b"complete table")
        if len(calls) == 1:
            # The first build has finished writing but hasn't published the file yet.
            if second_fails:
                with pytest.raises(OSError, match="connection reset"):
                    build.download_all(raw)
            else:
                build.download_all(raw)

    monkeypatch.setattr(build.urllib.request, "urlretrieve", retrieve)
    build.download_all(raw)

    assert len(calls) == 2
    assert (raw / "table.feather").read_bytes() == b"complete table"
    assert list(raw.iterdir()) == [raw / "table.feather"]
