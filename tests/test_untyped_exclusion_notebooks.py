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


def _assigns(notebook, marker, name):
    nb = json.loads((ROOT / "notebooks" / notebook).read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        src = "".join(cell["source"])
        if marker not in src:
            continue
        nodes = [n for n in ast.walk(ast.parse(src))
                 if isinstance(n, ast.Assign) and any(
                     isinstance(t, ast.Name) and t.id == name for t in n.targets)]
        assert nodes, f"{name} assignment not found in {notebook}"
        return sorted(nodes, key=lambda n: n.lineno)
    raise AssertionError(f"{marker!r} not found in {notebook}")


def test_taste_dopamine_top_intermediates_exclude_untyped_cells():
    # wiring.csv ranked a blank type second for bitter -> PAM01 (" 1.01e-06"):
    # every untyped intermediate summed into one "" bucket.
    nodes = _assigns("taste_dopamine.ipynb", "top_2syn_intermediates", "mt")
    ns = {"pd": pd, "mid": np.array([3.0, 3.0, 5.0]),
          "mc_type": np.array(["", "", "GNG322"])}
    exec(compile(ast.Module(nodes, []), "taste_dopamine.ipynb", "exec"), ns)
    assert list(ns["mt"].index) == ["GNG322"]


def test_thermosensation_dn_table_excludes_untyped_dns():
    # dn_within_3.csv carries blank cell_type rows (4 untyped DNs pooled and
    # ranked, e.g. rank 34 for VP1m both) although type_weights/overlap
    # already drop the "" bucket.
    nodes = _assigns("thermosensation.ipynb", "tdn = ", "tdn")
    d = pd.DataFrame({"type": ["", "", "DNc02"], "hop": [2, 2, 1],
                      "path_weight": [9.0, 9.0, 1.0], "w1": [0.0, 0.0, 1.0],
                      "w2": [0.0, 0.0, 0.0], "w3": [0.0, 0.0, 0.0],
                      "signed3": [0.0, 0.0, 1.0]})
    ns = {"d": d}
    exec(compile(ast.Module(nodes, []), "thermosensation.ipynb", "exec"), ns)
    assert list(ns["tdn"].index) == ["DNc02"]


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


def test_walking_inputs_by_type_excludes_untyped_cells():
    # by_type feeds the direct/two-step input rankings, the top-20 Jaccard
    # sets and candidate selection: pooling every untyped cell on a side
    # into ("", side) ranks unrelated cells as one input type, and a pooled
    # candidate would stimulate all of them.
    import collections

    nodes = _cell_nodes("walking_inputs.ipynb", "def by_type", "function", "by_type")
    assert len(nodes) == 1
    ns = {"collections": collections, "np": np,
          "ct": np.array(["A", "", "", "B", "A"]),
          "sd": np.array(["L", "L", "L", "L", "R"])}
    exec(compile(ast.Module(nodes, []), "walking_inputs.ipynb", "exec"), ns)

    agg = ns["by_type"](np.array([0.04, 0.03, 0.03, 0.02, 0.01]))
    assert dict(agg) == {("A", "L"): 0.04, ("B", "L"): 0.02, ("A", "R"): 0.01}
    assert dict(ns["by_type"](np.array([0.04, 0.03, 0.03, 0.02, 0.01]),
                              exclude={0})) == {("B", "L"): 0.02, ("A", "R"): 0.01}
