"""Tests for hemisphere selection in flybrain.build._pick_cells."""
import numpy as np
import pandas as pd

from flybrain.build import _pick_cells


def test_pick_cells_respects_explicit_side_and_matches_instance_side_tokens_only():
    cell_type = pd.Series(["DNa02", "DNa02", "DNa02", "DNa02", "DNa02", "MDN"])
    # Row 0: explicit L somaSide, even though instance contains "_RING" ("_R" substring).
    # Row 1: missing soma/root side, instance carries "_R" suffix -> should match R only.
    # Row 2: missing soma/root side, instance carries "_R1" numbered token -> should match R only.
    # Row 3: missing soma/root side, instance contains "_LAL" neuropil tag -> must NOT match L.
    # Row 4: explicit R somaSide, instance contains "_L_TARGET" -> must match R only, never L.
    # Row 5: different cell type.
    side = pd.Series(["L", "", "", "", "R", "L"])
    instance = pd.Series(["DNA02_RING", "DNA02_R", "DNA02_R1", "DNA02_LAL", "DNA02_L_TARGET", "MDN_L"])

    left = _pick_cells(cell_type, side, instance, ["DNa02"], "L")
    right = _pick_cells(cell_type, side, instance, ["DNa02"], "R")
    both = _pick_cells(cell_type, side, instance, ["DNa02"], None)

    assert np.array_equal(left, np.array([0], dtype=np.int32))
    assert np.array_equal(right, np.array([1, 2, 4], dtype=np.int32))
    assert np.array_equal(both, np.array([0, 1, 2, 3, 4], dtype=np.int32))
