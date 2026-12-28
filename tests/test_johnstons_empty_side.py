"""Johnston's organ tables must not report a side that has no cells.

JO-mz and JO-D are left-only in MaleCNS. The notebook used to drive/report
both sides unconditionally, so sim_called_counts.csv showed JO-mz R with
0 calls (a blank rerun, not a driven condition) and the wiring tables
carried n_cells=0 rows with fabricated/NaN values.
"""
import csv
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "notebooks" / "johnstons_organ"


def rows(name):
    with open(OUT / name, newline="") as fh:
        return list(csv.DictReader(fh))


def test_no_empty_side_rows():
    counts = {r["subgroup"]: r for r in rows("jo_subgroups.csv")}
    for name in ("sim_called_counts.csv", "sim_top_types.csv", "sim_dns.csv",
                 "wiring_relay_classes.csv", "wiring_input_fractions.csv"):
        for r in rows(name):
            n = int(counts[r["subgroup"]][f"n_cells_{r['side']}"])
            assert n > 0, f"{name}: {r['subgroup']} {r['side']} has no cells"


def test_no_nan_z_in_top_types():
    for r in rows("sim_top_types.csv"):
        assert r["z"].lower() != "nan", r
