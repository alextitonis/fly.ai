"""Tests that only the winning readout side is annotated in walking_inputs.ipynb."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr


def test_only_winners_annotated():
    root = Path(__file__).resolve().parents[1] / "notebooks"
    nb = json.loads((root / "walking_inputs.ipynb").read_text(encoding="utf-8"))
    table = pd.read_csv(root / "walking_inputs/simulated_responses.csv")
    env = dict(plt=plt, np=np, spearmanr=spearmanr, out_rows=table.to_dict("records"),
               TARGETS=["MDN", "DNa01", "DNa02", "DNg13"])
    exec("".join(nb["cells"][15]["source"]).split("ax.axhline")[0], env)
    got = [t.get_text() for t in env["ax"].texts]
    plt.close(env["fig"])
    want = [f"{r['stimulus']}→{r['readout']} {r['side']}" for r in env["best"].values()]
    print(len(got), sorted(set(got) - set(want)))
    assert len(want) == 7
    assert sorted(got) == sorted(want)
