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
ns = _extract("flybook/worker/episode.py", ["features"], {"np": np})

def test_impossible_counts_are_refused():
    for bad in (np.array([1.0, -2.0]), np.array([float("nan")]), np.array([float("inf")])):
        with pytest.raises(ValueError):
            ns["features"](bad)
    assert np.allclose(ns["features"](np.array([0.0, 3.0])), np.log1p([0.0, 3.0]))
