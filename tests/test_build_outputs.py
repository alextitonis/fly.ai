"""pytest tests/test_build_outputs.py -q -- flybrain.build output files.

A rebuild writes weights.npz, brain.npz and brain.json into the data folder,
over the previous build. The writes must be staged and renamed into place, so
a build that dies mid-write (full disk, Ctrl-C) leaves the previous, working
brain files untouched instead of a truncated brain.npz beside new weights --
which `ensure_data` then keeps forever because both files exist.
"""
import numpy as np
import pyarrow as pa
import pytest
from scipy import sparse

from flybrain import build as build_mod

MOTOR = ["DNg100", "DNa02", "DNp01", "MDN", "DNg11", "pIP10"]


def _tables():
    types, sides = [], []
    for t in MOTOR + ["R1-6"]:
        for side in ("L", "R"):
            types.append(t)
            sides.append(side)
    n = len(types)
    ids = list(range(100, 100 + n))
    ann = pa.table({
        "bodyId": ids,
        "superclass": ["cb_intrinsic"] * n,
        "flywireType": types,
        "type": types,
        "somaSide": sides,
        "rootSide": sides,
        "instance": [f"{t}_{s}" for t, s in zip(types, sides)],
        "somaLocation": [[0, 0, 0]] * n,
        "tosomaLocation": [[0, 0, 0]] * n,
    })
    nt = pa.table({"body": ids, "consensus_nt": ["acetylcholine"] * n})
    edges = pa.table({
        "body_pre": ids,
        "body_post": ids[::-1],
        "weight": [1.0] * n,
    })
    return ann, nt, edges


def _run_build(tmp_path, monkeypatch):
    ann, nt, edges = _tables()
    by_name = {
        "body-annotations-male-cns-v1.0-minconf-0.5.feather": ann,
        "body-neurotransmitters-male-cns-v1.0.feather": nt,
        "connectome-weights-male-cns-v1.0-minconf-0.5.feather": edges,
    }
    monkeypatch.setattr(build_mod, "download_all", lambda raw: None)
    monkeypatch.setattr(build_mod.feather, "read_table",
                        lambda path, **kw: by_name[path.name])
    monkeypatch.setattr(build_mod, "optic_columns",
                        lambda path: {100: ("L", 1, 1)})
    build_mod.build(tmp_path)


def test_failed_rebuild_keeps_previous_brain_files(tmp_path, monkeypatch):
    _run_build(tmp_path, monkeypatch)
    before = {name: (tmp_path / name).read_bytes()
              for name in ("weights.npz", "brain.npz", "brain.json")}
    # the built files are a loadable pair
    assert sparse.load_npz(tmp_path / "weights.npz").shape[0] == len(MOTOR) * 2 + 2
    assert np.load(tmp_path / "brain.npz")["ids"].size == len(MOTOR) * 2 + 2

    real_savez = np.savez

    def dying_savez(file, *args, **kwargs):
        if hasattr(file, "write"):
            file.write(b"partial")
        else:
            with open(file, "wb") as fh:
                fh.write(b"partial")
        raise OSError("No space left on device")

    monkeypatch.setattr(np, "savez", dying_savez)
    with pytest.raises(OSError, match="No space left"):
        _run_build(tmp_path, monkeypatch)
    monkeypatch.setattr(np, "savez", real_savez)

    for name, blob in before.items():
        assert (tmp_path / name).read_bytes() == blob, name
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "brain.json", "brain.npz", "weights.npz"]
