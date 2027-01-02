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

from types import SimpleNamespace
import numpy as np
import pytest
translator = SimpleNamespace(predict=lambda X: np.array([[0.9, 0.1]] * 6))
ns = _extract("flybook/worker/labels.py", ["thresholds_at"],
              {"np": np, "features": lambda X: X, "THRESHOLD_MIN_READS": 5})
truth = np.array(["mate"] * 6)

def test_impossible_precision_is_refused():
    for bad in (0.0, -0.5, 1.5, float("nan")):
        with pytest.raises(ValueError):
            ns["thresholds_at"](translator, ["mate", "nothing"], np.zeros((6, 2)), truth, bad)
    assert ns["thresholds_at"](translator, ["mate", "nothing"], np.zeros((6, 2)), truth, 0.95) == {"mate": 0.9}
