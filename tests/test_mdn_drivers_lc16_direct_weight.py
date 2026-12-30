"""Regression test for per-readout direct_weight on LC16_deep_dive rows in notebooks/mdn_drivers/analysis.py."""
from pathlib import Path
import sys

import numpy as np
import pytest
from scipy import sparse

NOTEBOOKS_DIR = Path(__file__).resolve().parents[1] / "notebooks"
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from mdn_drivers import analysis


class _StubBrain:
    n = 6
    batch = 2
    dt = 0.02
    cell_type = np.array(["LC16", "MDN", "MDN", "DNp09", "MAN", "VNC"], dtype=object)
    side = np.array(["L", "L", "R", "L", "L", "L"], dtype=object)
    superclass = np.array(
        ["visual_projection", "descending_neuron", "descending_neuron", "descending_neuron", "ascending_neuron", "vnc_motor"],
        dtype=object,
    )

    def cells(self, types, side=None):
        m = np.isin(self.cell_type, types)
        if side:
            m &= self.side == side
        return np.flatnonzero(m)

    def reset(self, seed):
        pass

    def step(self, inject=()):
        return [np.empty(0, dtype=np.int64) for _ in range(self.batch)]


def test_lc16_deep_dive_computes_direct_weight_for_each_readout_not_ipsilateral_mdn(tmp_path):
    brain = _StubBrain()
    # LC16 L (col 0) connects with distinct weights to MDN_L (0.4), MDN_R (0.1), DNp09_L (0.3), MAN_L (0.2), VNC_motor_L (0.5).
    W = sparse.csr_matrix(
        np.array(
            [
                [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                [0.4, 0.0, 0.0, 0.0, 0.0, 0.0],
                [0.1, 0.0, 0.0, 0.0, 0.0, 0.0],
                [0.3, 0.0, 0.0, 0.0, 0.0, 0.0],
                [0.2, 0.0, 0.0, 0.0, 0.0, 0.0],
                [0.5, 0.0, 0.0, 0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        )
    )
    ranks, _, _ = analysis.screen_mdn(brain, W)
    rows = analysis.run_screen(brain, W, ranks, tmp_path)

    main_w = {
        r["readout"]: r["direct_weight"]
        for r in rows
        if r["cell_type"] == "LC16" and r["side"] == "L" and r["set"] == "candidate" and r["strength"] == 1.0 and r["steps"] == 50
    }
    dive_w = {
        r["readout"]: r["direct_weight"]
        for r in rows
        if r["cell_type"] == "LC16_deep_dive" and r["side"] == "L" and r["strength"] == 1.0 and r["steps"] == 50
    }

    assert main_w["MDN_L"] == pytest.approx(0.4)
    assert main_w["MDN_R"] == pytest.approx(0.1)
    assert main_w["DNp09_L"] == pytest.approx(0.3)
    assert main_w["MAN_L"] == pytest.approx(0.2)
    assert main_w["VNC_motor_L"] == pytest.approx(0.0)
    assert dive_w == pytest.approx(main_w)
