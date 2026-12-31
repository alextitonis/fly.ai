"""Tests for the Shiu composition counts in notebooks/sugar_feeding.ipynb."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "sugar_feeding.ipynb"


def test_shiu_composition_counts_cover_only_the_20_surviving_ids():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    text = " ".join(
        " ".join("".join(cell.get("source", [])).split())
        for cell in nb["cells"]
        if cell.get("cell_type") == "markdown"
    )
    # 9 + 2 + 5 + 4 = 20, not 21: one of Shiu's IDs no longer exists at
    # FlyWire 783 (the mapping cell's saved output), so its type is unknown.
    assert "20 of Shiu's 21 'sugar' GRNs still exist at FlyWire 783" in text
    assert "LB3c ×9, LB3b ×2, LB3d ×5 and LB4b ×4" in text
    assert "Shiu's 21 'sugar' GRNs are, by later FlyWire typing" not in text
