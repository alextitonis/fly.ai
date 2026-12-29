"""Tests for untyped-neuron exclusion in notebooks/vision.ipynb Cell 11."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "vision.ipynb"


def _load_cell11_namespace(brain):
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    src = "".join(nb["cells"][11]["source"])
    # Execute everything up to print_tables(eye_results)
    cut = src[: src.index("def print_tables(")]
    ns = {"np": np, "brain": brain}
    exec(compile(cut, str(NOTEBOOK), "exec"), ns)
    return ns


def test_type_table_excludes_untyped_buckets_across_mixed_superclasses():
    brain = SimpleNamespace(
        cell_type=np.array(["Mi4", "Mi4", "", "", "", "SLP238"]),
        side=np.array(["L", "L", "", "", "L", "L"]),
        superclass=np.array([
            "ol_intrinsic",
            "ol_intrinsic",
            "cb_intrinsic",
            "vnc_sensory_tbc",
            "ol_intrinsic",
            "cb_intrinsic",
        ]),
    )
    ns = _load_cell11_namespace(brain)
    # Untyped cells have huge reliable positive diffs (+10 each), while Mi4 L has +4 each.
    diffs = [
        np.array([4.0, 4.0, 10.0, 11.0, 9.0, -3.0]),
        np.array([4.2, 3.8, 10.5, 10.5, 9.5, -3.2]),
        np.array([3.9, 4.1, 9.8, 10.2, 10.0, -2.8]),
        np.array([4.1, 3.9, 10.1, 9.9, 10.2, -3.1]),
        np.array([4.0, 4.0, 10.0, 10.0, 9.8, -2.9]),
    ]
    rows, n_rel, n_big = ns["type_table"](diffs)
    names = [r[0] for r in rows]
    assert names == ["Mi4 L", "SLP238 L"]
    assert all(not name.startswith(" ") for name in ns["ts_names"])
    assert n_rel == 2
    assert n_big == 0
