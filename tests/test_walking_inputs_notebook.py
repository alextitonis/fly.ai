"""Tests for direct-weight summary counts in notebooks/walking_inputs.ipynb Cell 20."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "walking_inputs.ipynb"
CSV_PATH = ROOT / "notebooks" / "walking_inputs" / "simulated_responses.csv"
TARGETS = {"MDN", "DNa01", "DNa02", "DNg13"}


def test_walking_inputs_direct_weight_counts_match_simulated_responses_csv():
    with CSV_PATH.open(encoding="utf-8") as fh:
        rows = [
            r for r in csv.DictReader(fh)
            if r["set"] == "candidate" and r["readout"] in TARGETS
        ]
    assert len(rows) == 352

    exc_strong = [r for r in rows if float(r["direct_weight"]) > 0.005]
    exc_strong_up = [r for r in exc_strong if r["call"] == "up"]
    inh_strong = [r for r in rows if float(r["direct_weight"]) < -0.005]
    inh_strong_called = [r for r in inh_strong if r["call"] != "none"]
    inh_all = [r for r in rows if float(r["direct_weight"]) < 0.0]
    inh_all_called = [r for r in inh_all if r["call"] != "none"]
    weak_called = [r for r in rows if abs(float(r["direct_weight"])) <= 0.005 and r["call"] != "none"]

    assert (len(exc_strong_up), len(exc_strong)) == (27, 45)
    assert (len(inh_strong_called), len(inh_strong)) == (0, 20)
    assert (len(inh_all_called), len(inh_all)) == (0, 40)
    assert len(weak_called) == 13

    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cell20 = " ".join("".join(nb["cells"][20]["source"]).split())
    assert "27 of 45 pairs with direct weight > 0.005 were called up, none down" in cell20
    assert "0 of 20 pairs with direct weight < −0.005 called; 0 of 40 with direct weight < 0" in cell20
    assert "13 called responses had no direct synapse above |w| = 0.005" in cell20


def test_walking_inputs_all_readout_counts_exclude_self_stimulation():
    """DNp09 L is both a literature candidate and a readout, so its self row
    (+47.62 Hz, called up) must not inflate the all-readout candidate counts:
    the random controls exclude walking cells and have no self row."""
    with CSV_PATH.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    cand = [r for r in rows if r["set"] == "candidate"]
    self_rows = [r for r in cand if r["stimulus"] == f"{r['readout']} {r['side']}"]
    assert [(r["stimulus"], r["delta_hz"], r["call"]) for r in self_rows] == [
        ("DNp09 L", "47.62", "up")
    ]
    non_self = [r for r in cand if r not in self_rows]
    assert (sum(r["call"] != "none" for r in non_self), len(non_self)) == (43, 703)
    assert sum(r["call_bh"] != "none" for r in non_self) == 60

    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cell15 = "".join(nb["cells"][15]["source"])
    assert 'r["stimulus"] != f"{r[\'readout\']} {r[\'side\']}"' in cell15
    cell20 = " ".join("".join(nb["cells"][20]["source"]).split())
    assert "43 of 703 non-self calls and controls 0 of 704" in cell20
    assert "candidates give 60 of 703" in cell20
