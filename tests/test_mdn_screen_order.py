"""screen_mdn must order equal rank_weight candidates deterministically.

Candidates are collected in a set, whose iteration order depends on hash
randomization; sorting by rank_weight alone therefore lets tied candidates
swap places between runs, which also changes run_screen's top-128 cut.
"""
import importlib.util
from pathlib import Path

import numpy as np
import pytest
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


class FakeScreenBrain:
    n = 7
    batch = 1
    dt = 0.02
    cell_type = np.array(["MDN", "MDN", "DNp09", "MAN", "MN1", "LC16", "LC16"])
    side = np.array(["L", "R", "L", "R", "L", "L", "R"])
    superclass = np.array([
        "descending",
        "descending",
        "descending",
        "descending",
        "vnc_motor",
        "visual_projection",
        "visual_projection",
    ])

    def cells(self, types, side=None):
        mask = np.isin(self.cell_type, types)
        if side is not None:
            mask &= self.side == side
        return np.flatnonzero(mask)

    def reset(self, seed=None):
        pass

    def step(self, inject=()):
        return np.empty(0, dtype=np.int64)


def test_run_screen_lc16_deep_dive_records_per_readout_direct_weight(tmp_path, monkeypatch):
    analysis = load_analysis()
    monkeypatch.setattr(analysis, "N_SEEDS", 1)
    monkeypatch.setattr(analysis, "WARM", 1)
    monkeypatch.setattr(analysis, "STEPS", 2)

    brain = FakeScreenBrain()
    rows_idx = np.array([0, 1, 2, 3, 4, 0, 1], dtype=int)
    cols_idx = np.array([5, 5, 5, 5, 5, 6, 6], dtype=int)
    weights = np.array([0.4, 0.15, -0.25, 0.3, 0.5, 0.1, 0.35], dtype=float)
    W = sparse.csr_matrix((weights, (rows_idx, cols_idx)), shape=(brain.n, brain.n))

    ranks, _, _ = analysis.screen_mdn(brain, W)
    out_rows = analysis.run_screen(brain, W, ranks, tmp_path)

    expected_L = {
        "MDN_L": 0.4,
        "MDN_R": 0.15,
        "DNp09_L": -0.25,
        "MAN_R": 0.3,
        "VNC_motor_L": 0.0,
    }
    main_L = {
        r["readout"]: r["direct_weight"]
        for r in out_rows
        if r["cell_type"] == "LC16" and r["side"] == "L" and r["set"] == "candidate" and r["strength"] == 1.0
    }
    assert main_L == pytest.approx(expected_L)

    for strength, steps in [(0.0, 50), (0.25, 50), (1.0, 50), (1.0, 200)]:
        dive_L = {
            r["readout"]: r["direct_weight"]
            for r in out_rows
            if (
                r["cell_type"] == "LC16_deep_dive"
                and r["side"] == "L"
                and r["strength"] == strength
                and r["steps"] == steps
            )
        }
        assert dive_L == pytest.approx(expected_L)

    dive_R = {
        r["readout"]: r["direct_weight"]
        for r in out_rows
        if r["cell_type"] == "LC16_deep_dive" and r["side"] == "R" and r["strength"] == 1.0 and r["steps"] == 50
    }
    assert dive_R == pytest.approx(
        {"MDN_L": 0.1, "MDN_R": 0.35, "DNp09_L": 0.0, "MAN_R": 0.0, "VNC_motor_L": 0.0}
    )
