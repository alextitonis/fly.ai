"""Verify in-place CSC wiring swaps refresh deterministic/CUDA CSR snapshots."""
import ast
import importlib.util
import json
from pathlib import Path

import numpy as np
from scipy import sparse

from conftest import A

ROOT = Path(__file__).resolve().parents[1]


def _load_bench_use_weights():
    spec = importlib.util.spec_from_file_location("bench_reservoir", ROOT / "scripts" / "bench_reservoir.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.use_weights


def _lift_node(nb_name: str, cell_idx: int, node_name: str, ns: dict):
    nb = json.loads((ROOT / "notebooks" / nb_name).read_text(encoding="utf-8"))
    tree = ast.parse("".join(nb["cells"][cell_idx]["source"]))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == node_name:
            exec(compile(ast.Module([node], []), nb_name, "exec"), ns)
            return ns[node_name]
    raise AssertionError(f"{node_name} not found in {nb_name} cell {cell_idx}")


def test_bench_reservoir_use_weights_refreshes_deterministic_brain(make_brain):
    use_weights = _load_bench_use_weights()
    det = make_brain(deterministic=True)
    fired = np.array([A], dtype=np.int64)
    before = det.synaptic_input(fired).copy()
    assert np.any(before != 0)

    use_weights(det, sparse.csr_matrix((det.n, det.n), dtype=np.float32))
    assert np.all(det.synaptic_input(fired) == 0)


def test_notebook_wiring_helpers_refresh_deterministic_brain(make_brain):
    fired = np.array([A], dtype=np.int64)
    for nb_name, cell_idx in [("reservoir.ipynb", 5), ("smell.ipynb", 21)]:
        det = make_brain(deterministic=True)
        orig = sparse.csc_matrix((det.weights.copy(), det.indices.copy(), det.indptr.copy()), shape=(det.n, det.n)).tocsr()
        before = det.synaptic_input(fired).copy()
        use_w = _lift_node(nb_name, cell_idx, "use_weights", {"brain": det, "sparse": sparse, "np": np})
        use_w(sparse.csr_matrix((det.n, det.n), dtype=np.float32))
        assert np.all(det.synaptic_input(fired) == 0), nb_name
        use_w(orig)
        assert np.array_equal(det.synaptic_input(fired), before), nb_name

    det = make_brain(deterministic=True)
    before = det.synaptic_input(fired).copy()
    scaled_cls = _lift_node("apl_sparseness.ipynb", 7, "scaled", {"np": np})
    with scaled_cls(det, [A], 0.0):
        assert np.all(det.synaptic_input(fired) == 0)
    assert np.array_equal(det.synaptic_input(fired), before)


def test_mdn_drivers_and_taste_dopamine_call_refresh_csr():
    for nb_name, cell_idx, expected in [("mdn_drivers.ipynb", 10, 2), ("taste_dopamine.ipynb", 20, 2)]:
        nb = json.loads((ROOT / "notebooks" / nb_name).read_text(encoding="utf-8"))
        src = "".join(nb["cells"][cell_idx]["source"])
        assert src.count("brain.refresh_csr()") == expected, nb_name
