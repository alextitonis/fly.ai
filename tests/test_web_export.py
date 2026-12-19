import json
import numpy as np
import pytest
from scipy import sparse

from flybrain.web import export_web


def _write_custom_brain(folder, W, superclass=None, side=None):
    n = W.shape[0]
    if superclass is None:
        superclass = np.array(["cb_intrinsic"] * n, dtype="<U24")
    if side is None:
        side = np.array([""] * n, dtype="<U2")
    sparse.save_npz(folder / "weights.npz", W.tocsr(), compressed=False)
    np.savez(
        folder / "brain.npz",
        ids=np.arange(n, dtype=np.int64),
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([0.0], dtype=np.float32),
        cell_type=np.array(["N"] * n, dtype="<U8"),
        side=side,
        superclass=superclass,
        positions=np.zeros((n, 3), dtype=np.float32),
        group_escape_L=np.array([], dtype=np.int32),
        group_escape_R=np.array([], dtype=np.int32),
    )


def test_export_web_empty_weights(tmp_path):
    src_dir = tmp_path / "brain"
    src_dir.mkdir()
    W = sparse.csr_matrix((5, 5), dtype=np.float32)
    _write_custom_brain(src_dir, W)

    out_dir = tmp_path / "web_empty"
    info = export_web(out_dir, data=src_dir)

    assert info["neurons"] == 5
    assert info["connections"] == 0
    assert info["weight_error_mean"] == 0.0
    assert info["weight_error_max"] == 0.0
    assert (out_dir / "meta.bin").is_file()
    assert (out_dir / "brain.json").is_file()
    loaded = json.loads((out_dir / "brain.json").read_text(encoding="utf-8"))
    assert loaded["connections"] == 0


def test_export_web_uniform_nonzero_weights(tmp_path):
    src_dir = tmp_path / "brain_uniform"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        np.array(
            [
                [0.0, 1.0, 0.0],
                [-1.0, 0.0, 1.0],
                [0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        )
    )
    _write_custom_brain(src_dir, W)

    out_dir = tmp_path / "web_uniform"
    info = export_web(out_dir, data=src_dir)

    assert info["neurons"] == 3
    assert info["connections"] == 3
    assert np.isfinite(info["weight_error_mean"])
    assert np.isfinite(info["weight_error_max"])
    assert (out_dir / "weights.0.bin").is_file()


def test_export_web_refuses_weights_above_one(tmp_path):
    # The v1 log code decodes magnitudes as exp(ln_min * (1 - q/127)), at most
    # 1: a weight of 2 used to clip to 1 (and weights all above 1 all decoded
    # to the minimum), silently rewriting the connectome.
    src_dir = tmp_path / "brain_big"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        np.array(
            [
                [0.0, 2.0, 0.0],
                [-0.5, 0.0, 1.0],
                [0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        )
    )
    _write_custom_brain(src_dir, W)

    with pytest.raises(ValueError, match="above 1"):
        export_web(tmp_path / "web_big", data=src_dir)


def test_export_web_refuses_nonfinite_weights(tmp_path):
    # NaN slips past a plain magnitude > 1 comparison (nan > 1 is False) and
    # the q cast would silently turn it into 0; inf is refused the same way.
    for i, bad in enumerate((float("nan"), float("inf"))):
        src_dir = tmp_path / f"brain_bad{i}"
        src_dir.mkdir()
        W = sparse.csr_matrix(
            np.array(
                [
                    [0.0, bad, 0.0],
                    [-0.5, 0.0, 1.0],
                    [0.0, 0.0, 0.0],
                ],
                dtype=np.float32,
            )
        )
        _write_custom_brain(src_dir, W)
        with pytest.raises(ValueError, match="non-finite"):
            export_web(tmp_path / f"web_bad{i}", data=src_dir)


def test_export_web_accepts_float32_rounding_hair_above_one(tmp_path):
    # build normalises in float32, so a legitimately built weight can land a
    # rounding hair above 1; that still decodes to 1 and must not be refused.
    src_dir = tmp_path / "brain_hair"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        np.array(
            [
                [0.0, 1.0000005, 0.0],
                [-0.5, 0.0, 1.0],
                [0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        )
    )
    _write_custom_brain(src_dir, W)
    info = export_web(tmp_path / "web_hair", data=src_dir)
    assert info is not None
    assert (tmp_path / "web_hair" / "weights.0.bin").is_file()


def test_export_web_fixture_brain(brain_dir, tmp_path):
    out_dir = tmp_path / "web_fixture"
    info = export_web(out_dir, data=brain_dir)
    assert info["neurons"] == 60
    assert info["connections"] > 0
    assert (out_dir / "meta.bin").is_file()


def test_export_web_preserves_normal_quantization(tmp_path):
    import gzip
    import struct

    src_dir = tmp_path / "brain_normal"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        np.array(
            [
                [0.0, 0.05, 0.0],
                [-0.25, 0.0, 0.5],
                [0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        )
    )
    _write_custom_brain(src_dir, W)

    out_dir = tmp_path / "web_normal"
    info = export_web(out_dir, data=src_dir)

    raw = gzip.decompress((out_dir / "weights.0.bin").read_bytes())
    magic, ver, n, nnz, ln_min = struct.unpack("<4sIIIf", raw[:20])
    assert magic == b"FLYW"
    assert ver == 1
    assert n == 3
    assert nnz == 3
    assert np.isclose(ln_min, np.log(0.05))
    assert np.isclose(info["ln_min"], np.log(0.05))



def _read_varints(buf: bytes, offset: int, count: int) -> tuple[list[int], int]:
    vals = []
    for _ in range(count):
        val = 0
        shift = 0
        while True:
            b = buf[offset]
            offset += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        vals.append(val)
    return vals, offset


def test_export_web_roundtrip_error_within_step(tmp_path):
    import gzip
    import struct

    src_dir = tmp_path / "brain_roundtrip"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        np.array(
            [
                [0.0, 0.05, 0.0],
                [-0.25, 0.0, 0.5],
                [0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        )
    )
    _write_custom_brain(src_dir, W)

    out_dir = tmp_path / "web_roundtrip"
    info = export_web(out_dir, data=src_dir)

    raw = gzip.decompress((out_dir / "weights.0.bin").read_bytes())
    magic, ver, n, nnz, ln_min = struct.unpack("<4sIIIf", raw[:20])
    assert magic == b"FLYW"
    assert ver == 1
    assert n == 3
    assert nnz == 3
    assert ln_min < 0.0

    _, off = _read_varints(raw, 20, n)
    _, off = _read_varints(raw, off, nnz)
    q = np.frombuffer(raw[off : off + nnz], dtype=np.uint8)
    assert q.size == nnz

    # Viewer formula: |w| ~ exp(ln_min * (1 - (q & 0x7F) / 127)), bit 7 = sign bit
    decoded_mag = np.exp(ln_min * (1.0 - (q & 0x7F) / 127.0))
    csc = W.tocsc()
    expected_mag = np.abs(csc.data.astype(np.float64))
    assert np.all(expected_mag < 1.0)

    rel_err = np.abs(decoded_mag - expected_mag) / expected_mag
    assert np.all(rel_err <= 0.06)
    assert info["neurons"] == 3
