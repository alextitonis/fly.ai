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
ns = _extract("drone/gestures.py", ["dn_features"], {"np": np})

def test_short_or_negative_counts_are_refused():
    for bad in (np.ones((2, 4, 3)), -np.ones((1, 10, 2)), np.full((1, 10, 2), np.nan)):
        with pytest.raises(ValueError):
            ns["dn_features"](bad)
    out = ns["dn_features"](np.ones((2, 10, 3)))
    assert out.shape == (2, 15) and (out > 0).all()
