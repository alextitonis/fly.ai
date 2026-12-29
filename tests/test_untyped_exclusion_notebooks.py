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


def test_thermosensation_partner_tables_exclude_untyped_cells():
    # partners_second.csv.gz carries blank cell_type rows (e.g. 106 cells ranked
    # 158 for VP1m both): every untyped second-order partner summed into one
    # "" bucket, although type_weights/overlap already drop that bucket.
    for name, marker in (("t1", "t1 = t1["), ("t2", "t2 = t2[")):
        nodes = _assigns("thermosensation.ipynb", marker, name)
        table = pd.DataFrame({"cells": [55.0, 3.0], "summed_weight": [9.0, 1.0],
                              "path_weight": [9.0, 1.0], "type_cells": [1358, 3]},
                             index=["", "KCg-m"])
        ns = {"pd": pd, name: table}
        exec(compile(ast.Module(nodes[1:2], []), "thermosensation.ipynb", "exec"), ns)
        assert list(ns[name].index) == ["KCg-m"]


def test_thermosensation_ranking_excludes_untyped_cells():
    # ranking.csv.gz carries 27 blank cell_type rows (1,358 cells pooled as one
    # type, is_dn=True, 3 of them consistent=True), inflating the consistent
    # type counts printed from RANK.
    nodes = _cell_nodes("thermosensation.ipynb", "def ranking(nm, wiring_):",
                        "function", "ranking")
    assert len(nodes) == 1
    types = np.array(["", "DNc02"])
    ns = {"np": np, "pd": pd, "TYPES_ALL": types, "TYPE_N": np.array([1358, 2]),
          "TYPE_OF_TS": types.copy(), "WIN_S": 1.0, "N_FLY": 2, "ct": types,
          "DN": np.array([True, True]), "OK": {"default": np.array([True, True])},
          "flies": lambda wiring_, nm: (np.array([[10.0, 10.0], [4.0, 4.0]])
                                        if nm != "blank" else np.zeros((2, 2)))}
    exec(compile(ast.Module(nodes, []), "thermosensation.ipynb", "exec"), ns)
    r = ns["ranking"]("hot L @1.0", "default")
    assert list(r.cell_type) == ["DNc02"]
