import gzip
import struct
import numpy as np
from scipy import sparse
from flybrain.web import export_web


def test_export_web_sensory_only_zero_connections(tmp_path):
    data = tmp_path / "data"
    out = tmp_path / "web"
    data.mkdir()
    # Two sensory neurons connected to each other: sensory_input=False drops all incoming sensory synapses -> nnz == 0
    W = sparse.csr_matrix(np.array([[0.0, 0.5], [0.5, 0.0]], dtype=np.float32))
    sparse.save_npz(data / "weights.npz", W)
    np.savez(
        data / "brain.npz",
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([-0.5], dtype=np.float32),
        cell_type=np.array(["ORN_a", "ORN_b"]),
        side=np.array(["L", "R"]),
        superclass=np.array(["sensory", "sensory"]),
    )
    info = export_web(out, data=data, sensory_input=False)
    assert info["neurons"] == 2
    assert info["connections"] == 0
    assert info["weight_error_max"] == 0.0
    raw = gzip.decompress((out / "weights.0.bin").read_bytes())
    magic, ver, n, nnz, ln_min = struct.unpack("<4sIIIf", raw[:20])
    assert magic == b"FLYW" and n == 2 and nnz == 0


def test_export_web_with_connections_unchanged(tmp_path):
    data = tmp_path / "data2"
    out = tmp_path / "web2"
    data.mkdir()
    W = sparse.csr_matrix(np.array([[0.0, 0.25], [-0.5, 0.0]], dtype=np.float32))
    sparse.save_npz(data / "weights.npz", W)
    np.savez(
        data / "brain.npz",
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([-0.5], dtype=np.float32),
        cell_type=np.array(["C1", "C2"]),
        side=np.array(["L", "R"]),
        superclass=np.array(["central", "central"]),
    )
    info = export_web(out, data=data, sensory_input=False)
    assert info["connections"] == 2
