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


def test_headline_checker_claims_match_the_headline_and_csvs():
    # The last cell rebuilds every quoted headline number from the committed
    # CSVs and asserts each built string appears in the first markdown cell.
    # Its scrambled-control claims once read "(43.7 Hz pooled)" and
    # "rates (13 Holm calls)", neither of which the headline contains (it
    # quotes both pooled rates and the 7 + 6 split), so re-running the cell
    # failed its own assert despite the saved "all match" output.
    import numpy as np
    import pandas as pd

    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    src = "".join(nb["cells"][-1]["source"])
    part = src[src.index("import json"):src.index("missing =")]
    out = NOTEBOOK.parent / "taste_dopamine"
    for name in ("calls", "summary", "wiring", "literature", "dan_types",
                 "settle", "compartments"):
        part = part.replace(f'OUT / "{name}.csv"', repr(str(out / f"{name}.csv")))
    part = part.replace('NB / "taste_dopamine.ipynb"', repr(str(NOTEBOOK)))
    dan = pd.read_csv(out / "dan_types.csv")
    namespace = {
        "pd": pd, "np": np, "TYPES": list(dan.type),
        "PAM_TYPES": list(dan[dan.family == "PAM"].type),
        "PPL1_TYPES": list(dan[dan.family == "PPL1"].type),
        "MODES": ("default", "sensory_off"),
    }
    exec(compile(part, str(NOTEBOOK), "exec"), namespace)
    claims, md = namespace["claims"], namespace["md"]
    assert [claim for claim in claims if claim not in md] == []
    assert any("42.4 Hz" in claim for claim in claims)
    assert any("7 + 6" in claim for claim in claims)
    assert any("20 of the 23 PAM/PPL1 types" in claim for claim in claims)
