"""Tests for partner-type rankings in notebooks/johnstons_organ.ipynb.

Cells without a MaleCNS type annotation (`ct == ""`) still share the `("", side)`
bin in `inv` so total output shares sum to 1, but they are thousands of distinct
untyped neurons rather than one cell type. Lifting the notebook's wiring cells
verifies that first-order, input-fraction, and second-order partner rankings
never report `""` as a partner type or pass `[""]` to `brain.cells(...)`.
"""
import ast
import json
from pathlib import Path

import numpy as np
from scipy import sparse

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "johnstons_organ.ipynb"


def _load_jo_wiring(ct, sd, W):
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))

    class DummyBrain:
        def cells(self, types, side=None):
            if "" in types:
                raise AssertionError("untyped bucket '' must never be queried as a relay cell type")
            m = np.isin(ct, list(types))
            if side is not None:
                m &= sd == side
            return np.flatnonzero(m)

    ns = {"np": np, "ct": ct, "sd": sd, "sc": np.full(len(ct), "central", dtype=object),
          "W": W, "brain": DummyBrain()}

    # Lift GROUPS/TYPES/SIDES/NCELLS/jo_idx from Cell 2 and out_weights/partner_rows from Cell 3.
    for cell_idx in (2, 3):
        tree = ast.parse("".join(nb["cells"][cell_idx]["source"]))
        keep = [
            node for node in tree.body
            if isinstance(node, (ast.Assign, ast.FunctionDef))
            and not (isinstance(node, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "rows" for t in node.targets))
        ]
        exec(compile(ast.Module(keep, []), str(NOTEBOOK), "exec"), ns)

    # Lift Cell 7's second-order partner loop (without CSV/stdout writer).
    tree7 = ast.parse("".join(nb["cells"][7]["source"]))
    keep7 = [node for node in tree7.body if isinstance(node, (ast.Assign, ast.For))][:2]
    return ns, keep7


def test_untyped_neurons_are_not_pooled_into_a_fake_top_partner_type():
    # Two JO-C R cells drive one typed partner CB3320 (weight 0.40) and four
    # unrelated untyped neurons (weight 0.15 each -> pooled 0.60 > 0.40).
    # CB3320 in turn drives typed DNp33 (0.30) and three untyped cells (0.20 each -> 0.60).
    ct = np.array(["JO-CA1", "JO-CM", "CB3320", "DNp33", "", "", "", ""], dtype=object)
    sd = np.array(["R", "R", "R", "R", "R", "R", "R", "L"], dtype=object)
    rows_i = [2, 4, 5, 6, 7, 3, 4, 5, 7]
    cols_j = [0, 0, 0, 1, 1, 2, 2, 2, 2]
    vals = [0.40, 0.15, 0.15, 0.15, 0.15, 0.30, 0.20, 0.20, 0.20]
    W = sparse.csr_matrix((vals, (rows_i, cols_j)), shape=(len(ct), len(ct)))

    ns, keep7 = _load_jo_wiring(ct, sd, W)
    first_order = ns["partner_rows"]("JO-C", "R", top=15)
    assert [r["target_type"] for r in first_order] == ["CB3320"]
    assert first_order[0]["rank"] == 1
    # Share of total subgroup output still divides by all postsynaptic output (0.40 / (0.40 + 0.60)).
    assert np.isclose(first_order[0]["share_of_output"], 0.40)

    # Cell 7 runs all GROUPS; here JO-C has only R cells so side falls back to R.
    exec(compile(ast.Module(keep7, []), str(NOTEBOOK), "exec"), ns)
    second_order = [r for r in ns["rows"] if r["subgroup"] == "JO-C"]
    assert [(r["via_type"], r["target_type"]) for r in second_order] == [("CB3320", "DNp33")]
