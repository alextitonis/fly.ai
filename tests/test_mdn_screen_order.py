"""screen_mdn must order equal rank_weight candidates deterministically.

Candidates are collected in a set, whose iteration order depends on hash
randomization; sorting by rank_weight alone therefore lets tied candidates
swap places between runs, which also changes run_screen's top-128 cut.
"""
import importlib.util
from pathlib import Path

import numpy as np
from scipy import sparse

ANALYSIS = Path(__file__).resolve().parents[1] / "notebooks" / "mdn_drivers" / "analysis.py"


def load_analysis():
    spec = importlib.util.spec_from_file_location("mdn_analysis", ANALYSIS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeBrain:
    # MDN on both sides plus three presynaptic types with equal weight.
    cell_type = np.array(["MDN", "MDN", "Zeta", "Alpha", "Mid"])
    side = np.array(["L", "R", "L", "L", "R"])

    def cells(self, types, side=None):
        mask = np.isin(self.cell_type, types)
        if side is not None:
            mask &= self.side == side
        return np.flatnonzero(mask)


def test_screen_mdn_breaks_rank_ties_by_type_and_side():
    analysis = load_analysis()
    brain = FakeBrain()
    # Each candidate drives MDN_L with weight 1.0, so all rank_weights tie.
    W = sparse.csr_matrix(
        (np.ones(3), (np.zeros(3, dtype=int), np.array([2, 3, 4]))), shape=(5, 5)
    )
    ranks, _, _ = analysis.screen_mdn(brain, W)
    assert [(r["cell_type"], r["side"]) for r in ranks] == [
        ("Alpha", "L"),
        ("Mid", "R"),
        ("Zeta", "L"),
    ]
    assert all(r["rank_weight"] == 1.0 for r in ranks)
