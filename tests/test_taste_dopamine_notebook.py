"""Tests for the MBON compartment totals in notebooks/taste_dopamine.ipynb.

The notebook is the source of truth, so `mbon_compartment_totals` is lifted
out of its cells rather than copied here.
"""
import ast
import json
import math
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "taste_dopamine.ipynb"


def notebook_totals():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.FunctionDef) and node.name == "mbon_compartment_totals":
                namespace = {}
                exec(compile(ast.Module([node], []), str(NOTEBOOK), "exec"), namespace)
                return namespace["mbon_compartment_totals"]
    raise AssertionError("mbon_compartment_totals not found in taste_dopamine.ipynb")


def test_multi_compartment_mbon_is_not_double_counted_in_total_or_share():
    # 100 synapses onto a gamma5+beta'2 MBON, 50 onto a gamma5 MBON and 50
    # onto a bracket-less MBON: 200 synapses onto MBONs in all, 150 of them
    # credited to gamma5. Summing the compartment credits instead reports
    # 250 synapses (the first MBON twice, the bracket-less one never) and a
    # top share of 0.6 rather than 150/200.
    top, share, total = notebook_totals()(
        [100.0, 50.0, 50.0], [["γ5", "β'2"], ["γ5"], []])
    assert top == "γ5"
    assert total == 200.0
    assert share == 0.75


def test_bracket_less_mbons_still_count_towards_the_total():
    # No compartment to credit, but the synapses onto MBONs are still real:
    # the total is 30 and there is no top compartment or share.
    top, share, total = notebook_totals()([10.0, 20.0], [[], []])
    assert top == ""
    assert math.isnan(share)
    assert total == 30.0
