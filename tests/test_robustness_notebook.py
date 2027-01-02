"""The robustness notebook's final cell checks every quoted number against
its CSVs, including that each checked string appears in the markdown.
The settled-labels sentence splits the bump out (it is judged seed by
seed), so the checker must quote that phrasing, not the old combined
"sugar ..., bump 8 of 25" string that no longer exists in the text.
"""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "robustness.ipynb"


def _norm(s):
    return re.sub(r"\s+", " ", s)


def _cells():
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]


def _not_settled(result):
    path = ROOT / "notebooks" / "robustness" / f"{result}_grid.csv"
    with path.open(newline="", encoding="utf-8") as f:
        return sum(row["settled"] == "False" for row in csv.DictReader(f))


def test_settled_check_strings_match_markdown_and_csvs():
    cells = _cells()
    md = _norm(" ".join("".join(c["source"]) for c in cells
                        if c["cell_type"] == "markdown"))
    checker = "".join(cells[-1]["source"])
    counts = {r: _not_settled(r)
              for r in ("sugar", "grooming", "escape", "apl", "bump")}
    combined = (f"sugar {counts['sugar']}, grooming {counts['grooming']}, "
                f"escape {counts['escape']}, APL {counts['apl']} of 25")
    bump = (f"at {counts['bump']} of 25 points at least one of the "
            f"16 seeds fails it")
    assert combined in md and combined in checker
    assert bump in md and bump in checker
    # the stale combined phrasing the checker used to require
    assert f"APL {counts['apl']}, bump {counts['bump']} of 25" not in checker
