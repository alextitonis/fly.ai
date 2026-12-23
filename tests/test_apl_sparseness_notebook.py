"""Tests for the per-seed table in notebooks/apl_sparseness.ipynb.

The notebook is the source of truth, so the functions under test are lifted
out of its cells rather than copied here.
"""
import ast
import json
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "apl_sparseness.ipynb"


def notebook_functions(*names):
    """Exec the named function definitions from the notebook's code cells."""
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    wanted = set(names)
    found = {}
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse("".join(cell["source"]))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in wanted:
                found[node.name] = node
    assert set(found) == wanted, f"missing from notebook: {wanted - set(found)}"
    namespace = {"np": np, "pd": pd, "combinations": combinations}
    # Helpers defined alongside per_seed_table (same cell) come too, so the
    # table can use them without the test naming them.
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse("".join(cell["source"]))
        if any(isinstance(n, ast.FunctionDef) and n.name == "per_seed_table" for n in tree.body):
            for node in tree.body:
                if isinstance(node, ast.FunctionDef):
                    exec(compile(ast.Module([node], []), str(NOTEBOOK), "exec"), namespace)
    for name in names:
        if name not in namespace:
            exec(compile(ast.Module([found[name]], []), str(NOTEBOOK), "exec"), namespace)
    return namespace


def sweep_frame(odor_ups, null_up):
    rows = []
    for odor, up in [("blank", np.zeros(4, bool)), ("null", null_up), *odor_ups.items()]:
        rows.append({
            "condition": "APL", "gain": 1, "seed": 0, "odor": odor, "strength": 1.0,
            "kc_up": up, "kc_counts": up.astype(int), "kc_per_step": 0.0,
            "kc_resp": 0.0, "kc_resp1": 0.0, "kc_resp5": 0.0,
            "pn_per_step": 0.0, "mbon_hz": 0.0, "mbons_moved": 0.0,
        })
    return pd.DataFrame(rows)


def test_one_empty_odor_does_not_nan_the_odor_null_jaccard():
    # jaccard(empty, empty) is NaN by design; the other odors still have a
    # well-defined overlap with the (empty) null set: 0. The seed's mean
    # must be over those, like the two pairwise Jaccards beside it, not NaN.
    per_seed_table = notebook_functions("jaccard", "per_seed_table")["per_seed_table"]
    frame = sweep_frame(
        {
            "A": np.array([True, False, False, False]),
            "B": np.array([False, True, False, False]),
            "C": np.zeros(4, bool),
        },
        null_up=np.zeros(4, bool),
    )
    table = per_seed_table(frame, 1.0)
    assert table["Jaccard odor-null"].iloc[0] == 0.0


def test_all_empty_odors_give_nan_without_a_warning():
    per_seed_table = notebook_functions("jaccard", "per_seed_table")["per_seed_table"]
    frame = sweep_frame(
        {"A": np.zeros(4, bool), "B": np.zeros(4, bool)},
        null_up=np.zeros(4, bool),
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        table = per_seed_table(frame, 1.0)
    assert np.isnan(table["Jaccard odor-null"].iloc[0])
