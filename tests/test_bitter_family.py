"""Tests that each paired contrast enters the Holm/BH family once in sugar_bitter.ipynb."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats


def test_one_test_per_contrast():
    root = Path(__file__).resolve().parents[1] / "notebooks"
    cells = json.loads((root / "sugar_bitter.ipynb").read_text())["cells"]
    R, S = {}, {}
    env = dict(np=np, pd=pd, stats=stats, R=R, S=S)
    src = "".join(cells[9]["source"])
    exec(src[src.index("def summary("):src.index("def show(")], env)
    d = np.arange(1, 12)
    d[1] = -2
    for mode in ("default", "sensory_input=False"):
        for suffix, dose, hz in [("", "", 50), (", dt=5 ms", ", sugar 100", 200)]:
            name = mode + suffix
            key = (name + dose, "bitter")
            base = pd.DataFrame(dict(seed=range(11), mn9_contra=12, other_hz=0,
                other_cells_hz=0, condition=key[0], sugar_hz=hz//2 if dose else hz,
                other="bitter"))
            R[name, "blank"] = base
            R[name, "bitter alone"] = base.assign(other_hz=hz)
            R[key] = pd.concat([base, base.assign(other_hz=hz, mn9_contra=12-d)])
            S[key] = env["summary"](R[key])
    exec("".join(cells[15]["source"]).split("everything.drop(")[0], env)
    p = env["raw"]
    # Signed ranks 1..11, minority sum 2. Subsets {}, {1}, {2} in each tail.
    print(len(p), env["holm"](p).min(), env["bh"](p).min())
    assert len(p) == 16
    assert env["holm"](p).min() == 16 * 6 / 2048
    assert env["bh"](p).min() == 2 * 6 / 2048
