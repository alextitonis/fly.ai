"""Tests for baseline 0-Hz target rates in notebooks/sugar_feeding.ipynb.

When `sweep` reuses a shared `"zero input"` baseline run (`cells=[]`), the
stimulated population's own 0-Hz spontaneous firing rate (e.g. bitter GRNs
resting at 50 Hz with sensory_input=True) must be measured on `cells`, not
overwritten with the empty-target baseline's `stim_hz = 0.0`.
"""
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "sugar_feeding.ipynb"


class SpontaneousBrain:
    """2-neuron fake brain where cell 0 fires spontaneously every step (50 Hz at dt=0.02 s)."""
    n = 2
    dt = 0.02

    def reset(self, seed=0):
        self.seed = seed

    def step(self, inject=()):
        # Cell 0 fires every step at rest; MN9 (cell 1) stays silent.
        return np.array([0], dtype=np.int32)


def load_sweep():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    namespace = {
        "np": np,
        "pd": pd,
        "WARM_S": 0.2,
        "WIN_S": 1.0,
        "KICK": 1.0,
        "RATES": [0, 5],
        "SEEDS": [0, 1],
        "mn9": {"L": np.array([1]), "R": np.array([1])},
    }
    wanted = {"trial", "sweep"}
    found = []
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.FunctionDef) and node.name in wanted:
                found.append(node)
    assert len(found) == 2
    exec(compile(ast.Module(found, []), str(NOTEBOOK), "exec"), namespace)
    return namespace["sweep"]


def test_shared_zero_input_baseline_preserves_target_spontaneous_stim_hz():
    sweep = load_sweep()
    brain = SpontaneousBrain()
    bitter = np.array([0], dtype=np.int64)

    base = sweep(brain, np.array([], np.int64), "zero input", rates=[0], seeds=[0, 1])
    with_base = sweep(brain, bitter, "bitter L", rates=[0, 5], seeds=[0, 1], baseline=base)
    direct = sweep(brain, bitter, "bitter L", rates=[0, 5], seeds=[0, 1], baseline=None)

    rate0 = with_base[with_base["rate"] == 0]["stim_hz"].to_numpy()
    direct0 = direct[direct["rate"] == 0]["stim_hz"].to_numpy()
    assert np.allclose(rate0, 50.0)
    assert np.allclose(rate0, direct0)
