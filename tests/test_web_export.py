import json
import numpy as np
from scipy import sparse

from flybrain.web import export_web


def _write_custom_brain(folder, W, superclass=None, side=None, omit_superclass=False):
    n = W.shape[0]
    if superclass is None:
        superclass = np.array(["cb_intrinsic"] * n, dtype="<U24")
    if side is None:
        side = np.array([""] * n, dtype="<U2")
    sparse.save_npz(folder / "weights.npz", W.tocsr(), compressed=False)
    extra = {} if omit_superclass else {"superclass": superclass}
    np.savez(
        folder / "brain.npz",
        ids=np.arange(n, dtype=np.int64),
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([0.0], dtype=np.float32),
        cell_type=np.array(["N"] * n, dtype="<U8"),
        side=side,
        **extra,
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

    degree, off = _read_varints(raw, 20, n)
    gaps, off = _read_varints(raw, off, nnz)
    q = np.frombuffer(raw[off : off + nnz], dtype=np.uint8)
    assert q.size == nnz

    # The stream is CSC: degree targets per presynaptic neuron, each target
    # stored as a gap from the previous target in its column (first absolute).
    # Decoding only the magnitudes would let a flipped sign bit or a wrong
    # target pass, so check the pairs and the signed weights, not just |w|.
    csc = W.tocsc()
    assert degree == np.diff(csc.indptr).tolist()
    targets = []
    pos = 0
    for count in degree:
        column = np.cumsum(gaps[pos : pos + count]).tolist()
        targets.extend(column)
        pos += count
    assert targets == csc.indices.tolist()

    # Viewer formula: |w| ~ exp(ln_min * (1 - (q & 0x7F) / 127)), bit 7 = sign bit
    decoded_mag = np.exp(ln_min * (1.0 - (q & 0x7F) / 127.0))
    assert (q >> 7).tolist() == (csc.data < 0).astype(np.uint8).tolist()
    decoded = np.where(q & 0x80, -decoded_mag, decoded_mag)
    expected = csc.data.astype(np.float64)
    assert np.all(np.abs(expected) < 1.0)

    rel_err = np.abs(decoded - expected) / np.abs(expected)
    assert np.all(rel_err <= 0.06)
    assert info["neurons"] == 3


def test_meta_bin_gzip_header_carries_no_timestamp(tmp_path):
    # The weights stream is written with mtime=0 so an export is
    # reproducible byte for byte; meta.bin used gzip.open, which stamps
    # the current time into the header, so two exports of the same brain
    # differed in meta.bin alone.
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        ([0.5], ([0], [1])),
        shape=(2, 2),
        dtype=np.float32,
    )
    _write_custom_brain(src_dir, W)
    out_dir = tmp_path / "web"
    export_web(out_dir, data=src_dir)
    header = (out_dir / "meta.bin").read_bytes()[:10]
    assert header[:3] == b"\x1f\x8b\x08"
    assert header[4:8] == b"\x00\x00\x00\x00"  # MTIME field


def test_export_web_keeps_unrelated_weights_files(tmp_path):
    # The stale-part cleanup globbed weights*.bin, so exporting into an
    # existing folder silently deleted unrelated files such as a
    # weights_backup.bin kept next to the site. Only weights.<n>.bin
    # parts from an earlier export may be removed.
    src_dir = tmp_path / "brain_keep"
    src_dir.mkdir()
    W = sparse.csr_matrix(
        ([0.5], ([0], [1])),
        shape=(2, 2),
        dtype=np.float32,
    )
    _write_custom_brain(src_dir, W)
    out_dir = tmp_path / "web_keep"
    out_dir.mkdir()
    (out_dir / "weights_backup.bin").write_bytes(b"backup")
    (out_dir / "weights-old.bin").write_bytes(b"old")
    (out_dir / "weights.7.bin").write_bytes(b"stale part")
    export_web(out_dir, data=src_dir)
    assert (out_dir / "weights_backup.bin").read_bytes() == b"backup"
    assert (out_dir / "weights-old.bin").read_bytes() == b"old"
    assert not (out_dir / "weights.7.bin").exists()
    assert (out_dir / "weights.0.bin").is_file()


def test_export_web_expands_a_tilde_in_the_output_folder(tmp_path, monkeypatch):
    # `flybrain export --web "~/site"` (quoted, or from a config file) must mean
    # the home folder, like every data path in flybrain.data does -- not a
    # literal "~" folder under the current directory.
    src_dir = tmp_path / "brain_tilde"
    src_dir.mkdir()
    _write_custom_brain(src_dir, sparse.csr_matrix((3, 3), dtype=np.float32))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))   # Windows' home
    monkeypatch.chdir(tmp_path)
    export_web("~/web_tilde", data=src_dir)
    assert (tmp_path / "web_tilde" / "meta.bin").is_file()
    assert not (tmp_path / "~").exists()


def test_export_web_split_parts_join_in_listed_order(tmp_path, monkeypatch):
    # Every fixture above fits in one weights.0.bin, so the split into
    # 40 MB parts -- the path the real 25M-connection export takes -- was
    # never exercised: a reversed or misnamed parts list in brain.json
    # would leave the browser joining the gzip stream in the wrong order.
    import gzip
    import struct

    import flybrain.web as web_mod

    rng = np.random.default_rng(0)
    W = sparse.csr_matrix((rng.random((30, 30)) < 0.3) * rng.uniform(0.01, 0.5, (30, 30)))
    src_dir = tmp_path / "brain_split"
    src_dir.mkdir()
    _write_custom_brain(src_dir, W.astype(np.float32))
    out_dir = tmp_path / "web_split"
    monkeypatch.setattr(web_mod, "PART_BYTES", 64)
    info = export_web(out_dir, data=src_dir)
    assert len(info["parts"]) > 2
    assert info["parts"] == [f"weights.{i}.bin" for i in range(len(info["parts"]))]
    assert json.loads((out_dir / "brain.json").read_text(encoding="utf-8"))["parts"] == info["parts"]
    blob = b"".join((out_dir / part).read_bytes() for part in info["parts"])
    assert all((out_dir / part).stat().st_size <= 64 for part in info["parts"])
    raw = gzip.decompress(blob)
    magic, ver, n, nnz, ln_min = struct.unpack("<4sIIIf", raw[:20])
    assert (magic, ver, n, nnz) == (b"FLYW", 1, 30, W.nnz)
    # Re-exporting unsplit into the same folder removes the stale higher parts.
    monkeypatch.setattr(web_mod, "PART_BYTES", 40_000_000)
    info = export_web(out_dir, data=src_dir)
    assert info["parts"] == ["weights.0.bin"]
    assert not (out_dir / "weights.1.bin").exists()


def test_export_web_brain_without_superclass(tmp_path):
    # FlyBrain loads a brain.npz from before superclass was recorded when
    # sensory_input=True (superclass is None) and refuses it with a clear
    # RuntimeError when sensory_input=False. export_web used to fail both
    # ways with a bare KeyError, so such a brain could not be exported at
    # all even keeping the sensory synapses.
    import gzip
    import struct

    import pytest

    src_dir = tmp_path / "brain_old"
    src_dir.mkdir()
    W = sparse.csr_matrix(np.array([[0.0, 0.5], [0.5, 0.0]], dtype=np.float32))
    _write_custom_brain(src_dir, W, omit_superclass=True)

    with pytest.raises(RuntimeError, match="no superclass"):
        export_web(tmp_path / "web_old_drop", data=src_dir)

    out_dir = tmp_path / "web_old_keep"
    info = export_web(out_dir, data=src_dir, sensory_input=True)
    assert info["neurons"] == 2
    assert info["connections"] == 2
    raw = gzip.decompress((out_dir / "meta.bin").read_bytes())
    magic, ver, n, hlen = struct.unpack("<4sIII", raw[:16])
    assert (magic, ver, n) == (b"FLYM", 1, 2)
    header = json.loads(raw[16:16 + hlen])
    assert header["superclasses"] == [""]
    assert header["sensory_input"] is True
