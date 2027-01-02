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
ns = _extract("drone/avoid.py", ["scatter_pillars"], {"np": np, "ARENA": 4.0})
scatter_pillars = ns["scatter_pillars"]

def test_scatter_says_when_it_cannot_place():
    assert len(scatter_pillars(1, n=3, gap=0.5)) == 3
    with pytest.raises(RuntimeError):
        scatter_pillars(1, n=8, gap=99.0)
    with pytest.raises(ValueError):
        scatter_pillars(1, n=-1)
