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
ns = _extract("drone/fire.py", ["auc"], {"np": np})
auc = ns["auc"]

def test_single_class_or_nan_is_refused():
    with pytest.raises(ValueError):
        auc(np.array([0.9, 0.8]), np.array([True, True]))
    with pytest.raises(ValueError):
        auc(np.array([0.9, float("nan")]), np.array([True, False]))
    assert auc(np.array([0.9, 0.1]), np.array([True, False])) == 1.0
