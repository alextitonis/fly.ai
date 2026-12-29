"""Verify untyped MaleCNS cells (ct == '') are not pooled as a single cell type in partner overlap or type rankings."""
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def test_thermosensation_type_weights_excludes_untyped_bucket_from_overlap():
    nb = json.loads((ROOT / "notebooks" / "thermosensation.ipynb").read_text(encoding="utf-8"))
    tree = ast.parse("".join(nb["cells"][8]["source"]))
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("type_weights", "overlap")]
    assert len(funcs) == 2

    # Pathway A drives typed VP2_l2PN (0.5) + untyped neuron #10 (0.5 -> pooled into "").
    # Pathway B drives typed CB0123 (0.5) + a completely different untyped neuron #99 (0.5 -> pooled into "").
    class Table:
        def __init__(self, weights):
            self.summed_weight = pd.Series(weights)
            self.path_weight = pd.Series(weights)

    wire = {
        ("hot", "L"): (Table({"": 0.5, "VP2_l2PN": 0.5, "TRN_VP2": 0.2}), Table({}), None, None),
        ("rand", "L"): (Table({"": 0.5, "CB0123": 0.5}), Table({}), None, None),
    }
    ns = {"WIRE": wire, "TRN_TYPES": {"TRN_VP2"}, "np": np, "pd": pd}
    exec(compile(ast.Module(funcs, []), "thermosensation.ipynb", "exec"), ns)

    wa = ns["type_weights"](("hot", "L"), 1)
    wb = ns["type_weights"](("rand", "L"), 1)
    assert "" not in wa.index and "" not in wb.index
    jac, wo, na, nb_cnt, shared = ns["overlap"](wa, wb)
    assert jac == 0.0 and wo == 0.0 and shared == 0


def test_antennal_grooming_ranking_excludes_untyped_cells():
    nb = json.loads((ROOT / "notebooks" / "antennal_grooming.ipynb").read_text(encoding="utf-8"))
    tree = ast.parse("".join(nb["cells"][13]["source"]))
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "ranking")

    class DummyBrain:
        n = 4

    ct = np.array(["JO-CE", "CB3320", "", ""], dtype=str)
    sd = np.array(["L", "L", "L", "L"], dtype=str)
    rates = np.array([[50.0], [20.0], [40.0], [40.0]])
    base = np.zeros((4, 1))
    ns = {"brain": DummyBrain(), "ct": ct, "sd": sd, "np": np}
    exec(compile(ast.Module([fn_node], []), "antennal_grooming.ipynb", "exec"), ns)

    rows = ns["ranking"](rates, base, exclude_jo=True, top=20)
    assert [r["cell_type"] for r in rows] == ["CB3320"]


def test_sugar_bitter_carrier_grouping_excludes_empty_type():
    nb = json.loads((ROOT / "notebooks" / "sugar_bitter.ipynb").read_text(encoding="utf-8"))
    src = "".join(nb["cells"][17]["source"])
    assert 'two[two["X type"] != ""]' in src
    assert "if not mc_type[j]:" in src


def _cell_nodes(notebook, marker, kind, name):
    nb = json.loads((ROOT / "notebooks" / notebook).read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        src = "".join(cell["source"])
        if marker not in src:
            continue
        if kind == "function":
            return [n for n in ast.parse(src).body
                    if isinstance(n, ast.FunctionDef) and n.name == name]
        nodes = [n for n in ast.walk(ast.parse(src))
                 if isinstance(n, ast.Assign) and any(
                     isinstance(t, ast.Name) and t.id == name for t in n.targets)]
        return sorted(nodes, key=lambda n: n.lineno)
    raise AssertionError(f"{marker!r} not found in {notebook}")


def test_vision_type_table_excludes_untyped_groups():
    # The stored target-right table ranks a blank type/side group of 134
    # untyped cells (labelled vnc_sensory_tbc) among the reliable types.
    funcs = _cell_nodes("vision.ipynb", "def type_table", "function", "type_table")
    assert len(funcs) == 1
    ns = {"np": np,
          "ts_names": np.array(["  ", " L", "R1-6 L"]),
          "ts_index": np.array([0] * 134 + [1] * 10 + [2] * 2),
          "ts_sizes": np.array([134, 10, 2]),
          "ts_super": np.array(["vnc_sensory_tbc", "cb_intrinsic", "ol_sensory"], dtype=object)}
    exec(compile(ast.Module(funcs, []), "vision.ipynb", "exec"), ns)
    diffs = np.tile(np.array([1.0] * 144 + [0.5] * 2), (5, 1))
    rows, n_rel, n_big = ns["type_table"](diffs)
    assert [r[0] for r in rows] == ["R1-6 L"]
    assert (n_rel, n_big) == (1, 0)


def test_escape_descending_table_excludes_untyped_dns():
    # descending.csv carries _L (3 cells) and _R (1 cell) rows: untyped DNs
    # pooled as one type/side in the Holm family.
    nodes = _cell_nodes("escape_response.ipynb", 'dn = brain.cells(["descending_neuron"])',
                        "assign", "dn")
    assert len(nodes) == 2

    class Brain:
        cell_type = np.array(["DNp01", "", "", "DNp04"])

        @staticmethod
        def cells(types):
            return np.array([0, 1, 2, 3])

    ns = {"brain": Brain(), "np": np}
    exec(compile(ast.Module(nodes, []), "escape_response.ipynb", "exec"), ns)
    assert ns["dn"].tolist() == [0, 3]


def test_mdn_vnc_targets_exclude_untyped_cells():
    # mdn_vnc_targets.csv carries blank cell_type rows (99 R cells labelled
    # vnc_motor, 95 L cells labelled vnc_intrinsic).
    nb = json.loads((ROOT / "notebooks" / "mdn_drivers.ipynb").read_text(encoding="utf-8"))
    src = "".join(nb["cells"][7]["source"])
    assert 'sorted(set(ct[vnc_mask]) - {""})' in src
    assert "if ct[j]:" in src
