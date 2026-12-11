"""The sugar notebooks' result CSVs must keep full-precision p-values.

Both notebooks round the raw Wilcoxon p (and the Holm/BH adjustments) to
two significant digits before writing numbers.csv /
sugar_feeding_numbers.csv, so the published p_holm/q_bh do not reproduce
from the published Wilcoxon p column. The summary functions are lifted
out of the notebook cells, as in test_apl_sparseness_notebook.py.
"""
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1] / "notebooks"


def notebook_function(notebook, name):
    nb = json.loads((ROOT / notebook).read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse("".join(cell["source"]))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == name:
                namespace = {"np": np, "pd": pd, "stats": stats}
                exec(compile(ast.Module([node], []), notebook, "exec"), namespace)
                return namespace[name]
    raise AssertionError(f"{name} not found in {notebook}")


# Paired differences whose exact Wilcoxon p needs more than 2 significant
# digits, so a .2g rounding is visible.
DIFFS = np.array([3, -1, 2, 4, -2, 5, 1, 6, -3, 2, 7, 1], float)


def expected_p():
    return stats.wilcoxon(DIFFS, zero_method="zsplit").pvalue


def test_sugar_feeding_summary_keeps_full_precision_p():
    summary = notebook_function("sugar_feeding.ipynb", "summary")
    seeds = np.arange(len(DIFFS))
    frame = pd.DataFrame({
        "input": ["sugar L"] * (2 * len(DIFFS)),
        "rate": [0] * len(DIFFS) + [50] * len(DIFFS),
        "seed": list(seeds) * 2,
        "mn9_contra": list(np.zeros(len(DIFFS))) + list(DIFFS),
        "mn9_ipsi": np.zeros(2 * len(DIFFS)),
        "stim_hz": [0.0] * len(DIFFS) + [9.1] * len(DIFFS),
    })
    table = summary(frame)
    row = table[table["rate (Hz)"] == 50].iloc[0]
    assert row["Wilcoxon p"] == expected_p()
    assert row["_p"] == expected_p()


def test_sugar_bitter_summary_keeps_full_precision_p():
    summary = notebook_function("sugar_bitter.ipynb", "summary")
    seeds = np.arange(len(DIFFS))
    frame = pd.DataFrame({
        "condition": ["default"] * (2 * len(DIFFS)),
        "sugar_hz": [50.0] * (2 * len(DIFFS)),
        "other": ["bitter"] * (2 * len(DIFFS)),
        "other_hz": [0] * len(DIFFS) + [50] * len(DIFFS),
        "seed": list(seeds) * 2,
        "mn9_contra": list(np.zeros(len(DIFFS))) + list(DIFFS),
        "other_cells_hz": [0.0] * len(DIFFS) + [10.0] * len(DIFFS),
    })
    table = summary(frame)
    row = table[table["added rate (Hz)"] == 50].iloc[0]
    assert row["Wilcoxon p"] == expected_p()
    assert row["_p"] == expected_p()
