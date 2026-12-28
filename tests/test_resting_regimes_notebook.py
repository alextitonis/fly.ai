"""The resting_regimes results-check cell must find the notebook from either
supported working directory (repository root or notebooks/), like
heading_bump.ipynb and taste_dopamine.ipynb do via ``NB / "<name>.ipynb"``.
"""
import json
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "resting_regimes.ipynb"


def test_results_check_reads_notebook_through_nb():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    sources = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    check = next(s for s in sources if "Every number in the results note" in s)
    # NB is Path("notebooks") from the root and Path(".") from notebooks/;
    # a bare Path("resting_regimes.ipynb") only exists in the second case.
    assert '(NB / "resting_regimes.ipynb").read_text()' in check
    assert 'NB = Path("resting_regimes.ipynb")' not in check
