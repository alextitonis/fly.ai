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

import numpy as np
import pytest
ns = _extract("drone/smoke.py", ["auc"], {"np": np})
auc = ns["auc"]

def test_auc_refuses_one_class():
    assert auc(np.array([0.9, 0.1]), np.array([1, 0])) == 1.0
    for score, y in [(np.array([0.9, 0.8]), np.array([1, 1])),
                     (np.array([0.9, 0.1]), np.array([1, 2])),
                     (np.array([float("nan"), 0.1]), np.array([1, 0]))]:
        with pytest.raises(ValueError):
            auc(score, y)
