"""Regression test for notebooks/grooming_silencing.ipynb against needed_cells.csv."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "grooming_silencing.ipynb"
NEEDED_CSV = ROOT / "notebooks" / "grooming_silencing" / "needed_cells.csv"


def test_grooming_silencing_markdown_matches_needed_cells_csv():
    with NEEDED_CSV.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 7
    abn1_rows = [r for r in rows if r["readout"] == "aBN1 L" and r["needed"] == "True"]
    assert len(abn1_rows) == 4
    adn2_on_abn1 = next(r for r in abn1_rows if r["set"] == "aDN" and r["cell_type"] == "DNge078")
    assert float(adn2_on_abn1["q_bh"]) < 0.05
    assert adn2_on_abn1["below_null_p1"] == "True"

    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cell0 = "".join(nb["cells"][0]["source"])
    cell22 = "".join(nb["cells"][22]["source"])

    assert "Two candidate cells (plus one JO-CM cell and aDN2 R, four needed calls in all)" in cell0
    assert "Silencing aDN2 R also trims aBN1 L by 0.72 Hz (norm 0.946, p = 0.0022, q = 0.0043): needed." in cell22
