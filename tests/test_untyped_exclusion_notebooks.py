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
    # wiring.csv ranked a blank type second for sugar -> PAM01 (" 1.01e-06"):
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


def test_sugar_feeding_responder_table_excludes_untyped_cells():
    # The default-brain responder table ranked a blank type third
    # (24.4 extra spikes), ahead of typed labellar types.
    nodes = _assigns("sugar_feeding.ipynb", "table = resp", "table")
    resp = pd.DataFrame({"type": ["", "", "GNG215"], "side": ["L", "L", "L"],
                         "superclass": ["cb_sensory", "cb_sensory", "cb_intrinsic"],
                         "hop": [1, 1, 1], "extra spikes": [30.0, 30.0, 25.0]})
    ns = {"resp": resp}
    exec(compile(ast.Module(nodes, []), "sugar_feeding.ipynb", "exec"), ns)
    assert "" not in ns["table"].index.get_level_values("type")
