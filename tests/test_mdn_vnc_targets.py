"""mdn_vnc_target_rows must group by superclass and keep every side.

Grouping by (cell type, side) alone merged the untyped ('') VNC cells of
both superclasses into one row labelled with the first cell's superclass --
in the committed table the untyped right row (99 cells, weight 0.016775...)
was labelled vnc_motor although the whole vnc_motor total is 0.002764... --
and sides outside L/R never reached the table at all (0.056910 of the
4.754106 vnc_intrinsic total was missing from mdn_vnc_targets.csv).
"""
import csv
import importlib.util
from pathlib import Path

import numpy as np
from scipy import sparse

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = ROOT / "notebooks" / "mdn_drivers" / "analysis.py"


def load_analysis():
    spec = importlib.util.spec_from_file_location("mdn_analysis", ANALYSIS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeBrain:
    # MDN L/R, then untyped VNC cells of both superclasses on the right,
    # one untyped intrinsic cell on a non-L/R side, and a typed motor cell.
    cell_type = np.array(["MDN", "MDN", "", "", "", "MN1"])
    side = np.array(["L", "R", "R", "R", "M", "L"])
    superclass = np.array(["descending_neuron", "descending_neuron",
                           "vnc_motor", "vnc_intrinsic", "vnc_intrinsic", "vnc_motor"])

    def cells(self, types, side=None):
        mask = np.isin(self.cell_type, types)
        if side is not None:
            mask &= self.side == side
        return np.flatnonzero(mask)


def test_untyped_cells_split_by_superclass_and_other_sides_kept():
    analysis = load_analysis()
    brain = FakeBrain()
    # MDN (columns 0, 1) drives rows 2..5 with weights 1, 2, 4, 8.
    W = sparse.csr_matrix(
        (np.array([1.0, 2.0, 4.0, 8.0]),
         (np.array([2, 3, 4, 5]), np.zeros(4, dtype=int))),
        shape=(6, 6),
    )
    rows = analysis.mdn_vnc_target_rows(brain, W)
    got = {(r["superclass"], r["cell_type"], r["side"]): r["direct_signed_weight"]
           for r in rows}
    assert got == {
        ("vnc_motor", "", "R"): 1.0,
        ("vnc_intrinsic", "", "R"): 2.0,
        ("vnc_intrinsic", "", "M"): 4.0,
        ("vnc_motor", "MN1", "L"): 8.0,
    }
    # Rows sum to the per-superclass outgoing totals.
    assert sum(r["direct_signed_weight"] for r in rows
               if r["superclass"] == "vnc_intrinsic") == 6.0
    assert sum(r["direct_signed_weight"] for r in rows
               if r["superclass"] == "vnc_motor") == 9.0


def test_committed_csv_motor_rows_sum_to_the_printed_motor_total():
    path = ROOT / "notebooks" / "mdn_drivers" / "mdn_vnc_targets.csv"
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    motor = sum(float(r["direct_signed_weight"]) for r in rows
                if r["superclass"] == "vnc_motor")
    # The notebook's printed superclass total: vnc_motor 0.0027642790228128433.
    # The untyped right row alone (0.016775...) exceeds it, so it cannot be motor.
    assert abs(motor - 0.0027642790228128433) < 1e-9
