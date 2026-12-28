"""Tests for top-32 driver-pair selection in notebooks/mdn_drivers.ipynb.

Each ranked candidate pair `(cell_type, side)` has two MDN readout rows in
`plotrows` (`MDN_L` and `MDN_R`). Selecting the top 32 pairs by wiring rank must
keep ranks 1..32 (all 32 candidate pairs, including the four Holm-significant
drivers at ranks 17, 18, 25 and 29), not slice the first 32 readout rows
(only ranks 1..16).
"""
import ast
import csv
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NOTEBOOK = REPO / "notebooks" / "mdn_drivers.ipynb"
RESPONSES = REPO / "notebooks" / "mdn_drivers" / "responses.csv"


def run_notebook_leader_selection(responses):
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    stmts = []
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse("".join(cell["source"]))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                names = {t.id for t in node.targets if isinstance(t, ast.Name)}
                if names & {"plotrows", "leaders"}:
                    stmts.append(node)
    assert len(stmts) == 2
    ns = {"responses": responses}
    exec(compile(ast.Module(stmts, []), str(NOTEBOOK), "exec"), ns)
    return ns["leaders"]


def test_top32_leader_selection_includes_all_32_ranked_driver_pairs():
    with open(RESPONSES, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if r["rank"] != "":
            r["rank"] = int(r["rank"])
        r["strength"] = float(r["strength"])
        r["steps"] = int(r["steps"])

    leaders = run_notebook_leader_selection(rows)
    distinct_pairs = {(r["cell_type"], r["side"]) for r in leaders}
    ranks = {int(r["rank"]) for r in leaders}

    assert len(distinct_pairs) == 32
    assert ranks == set(range(1, 33))
    # All four Holm-significant drivers in ranks 17..32 are included.
    for sig_rank in (17, 18, 25, 29):
        assert sig_rank in ranks
