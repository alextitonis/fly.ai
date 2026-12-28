"""Regression test: johnstons_organ second-order wiring must stay on the via side.

The first hop is picked per (type, side) from one subgroup side, so the
second hop must read that same (type, side)'s output. Dropping the side
sums the left and right copies of the via type together.
"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NOTEBOOK = REPO / "notebooks" / "johnstons_organ.ipynb"


def _second_order_cell():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    matches = [s for s in cells if "wiring_second_order.csv" in s]
    assert len(matches) == 1
    return matches[0]


def test_second_hop_uses_via_side():
    src = _second_order_cell()
    assert "brain.cells([TYPES[j]], side=SIDES[j])" in src
    assert "brain.cells([TYPES[j]])" not in src
    assert "via_side=SIDES[j]" in src
