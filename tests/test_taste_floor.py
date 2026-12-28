"""Tests for zero-difference ties in taste_dopamine.ipynb min_reachable_p."""
import json
from pathlib import Path

import numpy as np
import pandas as pd


def test_rate_floors():
    root = Path(__file__).resolve().parents[1] / "notebooks"
    nb = json.loads((root / "taste_dopamine.ipynb").read_text())
    data = pd.read_csv(root / "taste_dopamine/per_run.csv.gz")
    data = data[(data.draw < 0) & (data.measure == "rate")]
    env = dict(np=np, pd=pd, per_run=data)
    src = "".join(nb["cells"][25]["source"])
    exec(src.split('summary["p_holm"]')[0], env)
    rows = env["summary"]
    real = rows[rows.wiring == "real"]
    sample = real[(real["mode"] == "default") & (real.group == "sugar")
                  & (real.level == 10)].set_index("type")
    print(sample.loc[["PAM01", "PPL102"], ["p", "min_reachable_p"]])
    assert sample.loc["PPL102", "p"] == 0.21875
    assert sample.loc["PPL102", "min_reachable_p"] == 2 / 64
    assert sample.loc["PAM01", "min_reachable_p"] == 1
    assert real.groupby("mode").min_reachable_p.min().to_dict() == {
        "default": 2 / 2**14, "sensory_off": 2 / 2**13}
