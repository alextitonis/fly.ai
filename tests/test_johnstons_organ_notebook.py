"""Regression test for the DN weight summary in notebooks/johnstons_organ.ipynb.

The cell keeps only the top 8 DN (type, side) rows per subgroup and side for
wiring_dns.csv, so the printed sum over those rows is a top-8 sum, not the
total weight onto descending neurons. The label must say so.
"""
import json
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "johnstons_organ.ipynb"


def test_dn_weight_summary_is_labelled_top8_not_total():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    sources = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    cell = next(s for s in sources if "wiring_dns.csv" in s)
    assert "got[:8]" in cell  # rows are truncated before the sum
    assert "top-8 DN" in cell
    assert "total |weight| onto DNs" not in cell
