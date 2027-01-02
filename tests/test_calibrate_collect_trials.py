import ast
from pathlib import Path

def _extract(rel, names, ns):
    tree = ast.parse((Path(__file__).resolve().parent.parent / rel).read_text())
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names), names
    for n in nodes:
        n.decorator_list = []
    exec(compile(ast.Module(body=nodes, type_ignores=[]), rel, "exec"), ns)
    return ns

import time
from types import SimpleNamespace
import numpy as np
import pytest
ns = _extract("flybook/worker/calibrate.py", ["collect"],
              {"np": np, "time": time, "Episodes": object})
eps = SimpleNamespace(words=["a", "b"], brain=SimpleNamespace(batch=4),
                      run=lambda stim, seed: (np.zeros((len(stim), 3)), None))

def test_impossible_trials_are_refused_up_front():
    for trials in (0, -5):
        with pytest.raises(ValueError):
            ns["collect"](eps, trials, 0, "train")
    X, y = ns["collect"](eps, 2, 0, "train")
    assert X.shape == (4, 3) and len(y) == 4
