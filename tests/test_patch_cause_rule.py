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
ns = _extract("flybook/worker/patch.py", ["PatchRunner"],
              {"np": np, "Episodes": object, "ActionReader": object, "clean": lambda s: s,
               "CHANNELS": ["loom", "target", "bump"], "SOCIAL_MIN": 0.02, "AMOUNT": 1.0})
runner = object.__new__(ns["PatchRunner"]); runner.eps = SimpleNamespace(stim=10)
result = {"peak": np.array([[0.5, 0.0, 0.0]]), "social": np.array([[2.0, 0.0, 0.0]]),
          "source": np.array([[[0.0, 1.0], [0.0, 0.0], [0.0, 0.0]]])}

def test_impossible_rule_is_refused():
    for rule in ({"kind": "peek", "threshold": 0.02}, {"kind": "peak", "threshold": float("nan")},
                 {"kind": "total", "threshold": -0.1}):
        with pytest.raises(ValueError):
            runner.cause(result, 0, rule)
    assert runner.cause(result, 0, {"kind": "peak", "threshold": 0.02})["channel"] == "loom"
