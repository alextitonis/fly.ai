"""Regression test for hemisphere scoping of second-order relays in notebooks/johnstons_organ.ipynb Cell 7."""
from scipy import sparse
import numpy as np

from test_johnstons_organ_notebook import _load_jo_wiring


def test_second_order_partners_follow_only_the_driven_relay_side():
    # JO-C L (cell 0) drives ipsilateral relay CB3320 L (cell 1, weight 0.50),
    # which in turn drives ipsilateral DNp33 L (cell 3, weight 0.30).
    # Contralateral CB3320 R (cell 2) receives NO input from JO-C L, but drives
    # DNp01 R (cell 4, weight 0.90). Cell 7 must follow CB3320 on SIDES[j] ("L"),
    # not pool contralateral CB3320 R via brain.cells([TYPES[j]]) without side=.
    ct = np.array(["JO-CA1", "CB3320", "CB3320", "DNp33", "DNp01"], dtype=object)
    sd = np.array(["L", "L", "R", "L", "R"], dtype=object)
    W = sparse.csr_matrix(
        ([0.50, 0.30, 0.90], ([1, 3, 4], [0, 1, 2])),
        shape=(len(ct), len(ct)),
    )

    ns, keep7 = _load_jo_wiring(ct, sd, W)
    exec(compile(__import__("ast").Module(keep7, []), "johnstons_organ.ipynb", "exec"), ns)
    joc_rows = [r for r in ns["rows"] if r["subgroup"] == "JO-C"]
    assert [(r["via_type"], r["target_type"], r["target_side"], r["weight"]) for r in joc_rows] == [
        ("CB3320", "DNp33", "L", 0.30)
    ]
