"""Downloaded brain files are readable beyond the downloading user.

download() writes through a NamedTemporaryFile, which is created 0o600, and
replaced the target with it unchanged: in a shared data folder (or after a
sudo download) every other user/service then got PermissionError loading a
brain has_data() reported present. A locally built file is 0o644 by umask.
"""
import hashlib
import os
import stat

import pytest

from flybrain import data as data_mod


@pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX")
def test_downloaded_brain_file_is_not_owner_only(tmp_path, monkeypatch):
    good = b"the real brain bytes"
    monkeypatch.setattr(data_mod, "FILES", {"brain.npz": hashlib.sha256(good).hexdigest()})
    source = tmp_path / "source"
    source.mkdir()
    (source / "brain.npz").write_bytes(good)
    target = tmp_path / "data"

    data_mod.download(target, url=source.as_uri())

    assert (target / "brain.npz").read_bytes() == good
    assert stat.S_IMODE((target / "brain.npz").stat().st_mode) == 0o644
