"""Johnston's organ channels on the real MaleCNS connectome (issue #99, notebooks/johnstons_organ.ipynb).

Main wiring findings checked here, from the published MaleCNS v1.0 weight matrix (no simulation, a few seconds):

* the JON subgroups are wired to near-disjoint sets of downstream cell types, so the sound (JO-A/B) and
  deflection (JO-C/E) channels stay separate at the first synapse;
* the deflection subgroup JO-E supplies most of the JON input to the AMMC projection neurons (SAD*), per cell
  more than JO-A or JO-B, so the sound subgroup is not the dominant driver of that relay in this connectome;
* JO-F, the mixed group, sends most of its output to other JONs rather than out of the antenna.

Only the wiring tests need brain data ($FLY_DATA or the default folder). The CSV check runs offline.
"""
import csv
import os
from pathlib import Path

import numpy as np
import pytest
from scipy import sparse

from flybrain.data import DATA, has_data

GROUPS = {
    "JO-A": ["JO-A", "JO-A1", "JO-A2", "JO-A3", "JO-A4"],
    "JO-B": ["JO-B", "JO-B1_a", "JO-B1_b", "JO-B1_c", "JO-B2", "JO-B3", "JO-B4_a", "JO-B4_b"],
    "JO-C": ["JO-CA1", "JO-CA2", "JO-CL", "JO-CM"],
    "JO-D": ["JO-DA", "JO-DP"],
    "JO-E": ["JO-ED1", "JO-ED2_a", "JO-ED2_b", "JO-ED2_c", "JO-EV1", "JO-EV2", "JO-EV3", "JO-EV4", "JO-EV5", "JO-EV6"],
    "JO-F": ["JO-FD1", "JO-FD2", "JO-FV"],
    "JO-mz": ["JO-mz"],
}
JO_TYPES = set(sum(GROUPS.values(), [])) | {"JO-unclear"}


def test_control_baselines_match_called_counts():
    """The real count must use the same (type, side) pairs in both tables."""
    folder = Path(__file__).parent / "johnstons_organ"
    with (folder / "sim_called_counts.csv").open(newline="") as fh:
        counts = {(r["subgroup"], r["side"], r["strength"]): int(r["n_called"])
                  for r in csv.DictReader(fh)}
    pairs = {key: set() for key in counts}
    with (folder / "sim_called.csv").open(newline="") as fh:
        for r in csv.DictReader(fh):
            pairs[r["subgroup"], r["side"], r["strength"]].add((r["cell_type"], r["cell_side"]))
    assert counts == {key: len(hits) for key, hits in pairs.items()}
    with (folder / "sim_controls.csv").open(newline="") as fh:
        controls = list(csv.DictReader(fh))
    assert {r["control"] for r in controls if r["control"].startswith("shuffled")} == {
        "shuffled JO-A L", "shuffled JO-C L"
    }
    assert any(r["control"].startswith("random sensory") for r in controls)
    for row in controls:
        name = row["control"]
        group, side = ("JO-C", "L") if name.startswith("random sensory") else name.split()[1:]
        assert int(row["real_n_called"]) == counts[group, side, row["strength"]]


@pytest.fixture(scope="module")
def cns():
    # FLY_DATA can arrive unexpanded ("~/fly-data", from Docker Compose / systemd / CI YAML)
    # or blank; has_data/FlyBrain expand it, but the direct weights.npz load below does not.
    data = Path(os.environ.get("FLY_DATA", "").strip() or DATA).expanduser()
    if not has_data(data):
        pytest.skip("MaleCNS brain data not downloaded (run `flybrain download`)")
    from flybrain import FlyBrain
    brain = FlyBrain(data=data, device="cpu")
    W = sparse.load_npz(data / "weights.npz").tocsr()
    ct = brain.cell_type.astype(str)
    return brain, W, ct, brain.side.astype(str)


def _cells(brain, types, side):
    return brain.cells(types, side=side)


def test_subgroup_sizes(cns):
    """JO-unclear is large (102 cells) and cannot be assigned to a subgroup, so every table keeps it apart."""
    brain = cns[0]
    n = {g: len(brain.cells(t)) for g, t in GROUPS.items()}
    assert n["JO-A"] == 50 and n["JO-C"] == 68 and n["JO-E"] == 267
    assert n["JO-D"] == len(_cells(brain, GROUPS["JO-D"], "L")) == 8
    assert len(brain.cells(["JO-unclear"])) == 102


def test_subgroups_target_near_disjoint_types(cns):
    brain, W, ct, sd = cns

    def partners(g):
        idx = _cells(brain, GROUPS[g], "L")
        out = np.asarray(W[:, idx].sum(axis=1)).ravel()
        agg = {}
        for j in np.flatnonzero(out):
            if ct[j] not in JO_TYPES:
                agg[(ct[j], sd[j])] = agg.get((ct[j], sd[j]), 0.0) + out[j]
        top = sorted(agg.items(), key=lambda kv: -abs(kv[1]))[:20]
        return {pair for pair, _ in top}

    pairs = [("JO-A", "JO-B"), ("JO-A", "JO-C"), ("JO-A", "JO-E"), ("JO-B", "JO-C"), ("JO-B", "JO-E"), ("JO-C", "JO-E")]
    for a, b in pairs:
        sa, sb = partners(a), partners(b)
        jac = len(sa & sb) / len(sa | sb)
        assert jac <= 0.30, f"{a} and {b} share too many top-20 partners (Jaccard {jac:.2f})"


def test_jo_e_supplies_most_jons_to_ammc_projection_neurons(cns):
    """SAD* are the AMMC projection neurons (aBN1 = SAD093). Weights are normalised per postsynaptic cell,
    so summing a subgroup's columns over one SAD cell is the fraction of that cell's input it supplies."""
    brain, W, ct, sd = cns
    sad = np.array([t.startswith("SAD") for t in ct]) & (sd == "L")

    def frac(g):
        idx = _cells(brain, GROUPS[g], "L")
        return np.asarray(W[:, idx].sum(axis=1)).ravel()[sad].mean()

    e, c, b, a = frac("JO-E"), frac("JO-C"), frac("JO-B"), frac("JO-A")
    assert e > 0.05, f"JO-E supplies only {e:.3f} of a SAD cell's input"
    assert e > 3 * c and e > 3 * b and e > 10 * a, f"SAD input: E {e:.3f} C {c:.3f} B {b:.3f} A {a:.3f}"

    # per cell, so the comparison does not just follow subgroup size
    per = {g: frac(g) / len(_cells(brain, GROUPS[g], "L")) for g in ("JO-A", "JO-B", "JO-C", "JO-E")}
    assert per["JO-E"] > 1.8 * per["JO-A"], per
    assert per["JO-E"] > 1.8 * per["JO-B"], per


def test_jo_f_stays_among_jons(cns):
    brain, W, ct, sd = cns
    idx = _cells(brain, GROUPS["JO-F"], "L")
    out = np.asarray(W[:, idx].sum(axis=1)).ravel()
    to_jo = sum(v for j, v in enumerate(out) if ct[j] in JO_TYPES)
    assert to_jo / np.abs(out).sum() > 0.30, "JO-F no longer routes mostly to other JONs"
