"""Tests for H2's expected motion direction in notebooks/t4t5_direction.ipynb.

In both blowfly physiology (Hausen 1984; Farrow, Haag & Borst 2006) and the
MaleCNS connectome (lobula plate layer 2, T4b/T5b -> H2), H2's ipsilateral
preferred direction is back-to-front (BtF), like H1, not front-to-back (FtB).
The notebook is the source of truth, so EXPECTED, pref_dir and null_dir are
lifted out of its cells rather than copied here.
"""
import ast
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from flybrain.data import DATA, has_data

REPO = Path(__file__).resolve().parents[1]
NOTEBOOK = REPO / "notebooks" / "t4t5_direction.ipynb"
NB_OUT = REPO / "notebooks" / "t4t5_direction"


def load_notebook_defs():
    """Extract EXPECTED, GROUP_TYPES, pref_dir and null_dir from t4t5_direction.ipynb."""
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    namespace = {}
    wanted_assigns = {"GROUP_TYPES", "EXPECTED"}
    wanted_funcs = {"pref_dir", "null_dir"}
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse("".join(cell["source"]))
        keep = []
        for node in tree.body:
            if isinstance(node, ast.Assign):
                names = {t.id for t in node.targets if isinstance(t, ast.Name)}
                if names & wanted_assigns:
                    keep.append(node)
            elif isinstance(node, ast.FunctionDef) and node.name in wanted_funcs:
                keep.append(node)
        if keep:
            exec(compile(ast.Module(keep, []), str(NOTEBOOK), "exec"), namespace)
    missing = (wanted_assigns | wanted_funcs) - set(namespace)
    assert not missing, f"missing from notebook: {missing}"
    return namespace


def test_expected_direction_for_h2_is_back_to_front():
    ns = load_notebook_defs()
    expected = ns["EXPECTED"]
    pref_dir = ns["pref_dir"]
    null_dir = ns["null_dir"]

    assert expected["T4a"] == "FtB" and expected["T5a"] == "FtB"
    assert expected["T4b"] == "BtF" and expected["T5b"] == "BtF"
    assert expected["HS"] == "FtB"
    assert expected["H1"] == "BtF"
    assert expected["H2"] == "BtF"
    assert pref_dir("H2") == "BtF"
    assert null_dir("H2") == "FtB"


def test_saved_summary_and_trace_use_btf_minus_ftb_for_h2():
    per_seed = pd.read_csv(NB_OUT / "per_seed.csv.gz", compression="gzip")
    ok = per_seed[per_seed["settled"] & (per_seed["wiring"] == "real") & (per_seed["type"] == "H2")]
    grat = ok[ok["condition"].str.startswith("grating ")]

    summary = pd.read_csv(NB_OUT / "summary.csv")
    trace = pd.read_csv(NB_OUT / "trace.csv")

    for side in ("L", "R"):
        sub = grat[grat["side"] == side]
        ftb = sub[sub["condition"].str.endswith(" FtB")].groupby("seed")["rate_hz"].mean()
        btf = sub[sub["condition"].str.endswith(" BtF")].groupby("seed")["rate_hz"].mean()
        diff = btf - ftb
        dsi = (btf - ftb) / (btf + ftb)

        pn_row = summary[
            (summary["test"] == "pref - null, pooled gratings (Hz)")
            & (summary["wiring"] == "real")
            & (summary["type"] == "H2")
            & (summary["side"] == side)
        ].iloc[0]
        dsi_row = summary[
            (summary["test"] == "DSI, pooled gratings")
            & (summary["wiring"] == "real")
            & (summary["type"] == "H2")
            & (summary["side"] == side)
        ].iloc[0]
        tr_row = trace[(trace["type"] == "H2") & (trace["side"] == side)].iloc[0]

        assert pn_row["pref"] == "BtF" and dsi_row["pref"] == "BtF" and tr_row["pref"] == "BtF"
        assert np.isclose(pn_row["mean"], diff.mean(), rtol=0, atol=1e-12)
        assert np.isclose(pn_row["min"], diff.min(), rtol=0, atol=1e-12)
        assert np.isclose(pn_row["max"], diff.max(), rtol=0, atol=1e-12)
        assert np.isclose(dsi_row["mean"], dsi.mean(), rtol=0, atol=1e-12)
        assert np.isclose(tr_row["pref_minus_null"], diff.mean(), rtol=0, atol=1e-12)
        assert np.isclose(tr_row["DSI"], dsi.mean(), rtol=0, atol=1e-12)


def test_malecns_h2_t4t5_input_matches_notebook_expected_direction():
    data = Path(os.environ.get("FLY_DATA", "").strip() or DATA)
    if not has_data(data):
        pytest.skip("MaleCNS brain data not downloaded (run `flybrain download`)")

    ns = load_notebook_defs()
    expected = ns["EXPECTED"]
    brain_npz = np.load(data / "brain.npz", allow_pickle=False)
    ct = brain_npz["cell_type"].astype(str)
    side = brain_npz["side"].astype(str)
    w_csr = sparse.load_npz(data / "weights.npz").tocsr()

    for s in ("L", "R"):
        h2 = np.flatnonzero((ct == "H2") & (side == s))
        assert len(h2) == 1
        row = int(h2[0])
        sl = slice(w_csr.indptr[row], w_csr.indptr[row + 1])
        pre_ct = ct[w_csr.indices[sl]]
        weights = w_csr.data[sl].astype(np.float64)

        b_weight = float(weights[np.isin(pre_ct, ["T4b", "T5b"])].sum())
        a_weight = float(weights[np.isin(pre_ct, ["T4a", "T5a"])].sum())
        all_t4t5 = float(np.abs(weights[np.isin(pre_ct, [f"T{k}{x}" for k in (4, 5) for x in "abcd"])]).sum())

        assert b_weight > 0.80
        assert b_weight / all_t4t5 > 0.99
        assert abs(a_weight) < 0.001
        assert expected["H2"] == expected["T4b"] == expected["T5b"] == "BtF"


def test_moving_above_blank_except_t5c_left():
    # Results claimed every subtype fires above the blank for moving
    # gratings, but T5c left is below it in the committed CSV.
    import csv as _csv
    with (NB_OUT / "t4t5_ds.csv").open(newline="", encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    neg = [r for r in rows if float(r["moving_minus_blank"]) < 0]
    assert [(r["type"], r["side"]) for r in neg] == [("T5c", "L")]
    assert f"{float(neg[0]['moving_minus_blank']):+.4f}" == "-0.0017"
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    md = " ".join(" ".join("".join(c["source"]).split()) for c in nb["cells"] if c["cell_type"] == "markdown")
    assert "15 of the 16 subtype" in md and "Every T4 and T5 subtype fires" not in md
