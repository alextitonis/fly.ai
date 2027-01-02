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
ns = _extract("drone/chirp.py", ["mics"], {"np": np, "LOUD": 1.0})
mics = ns["mics"]

def test_mics_refuses_impossible_speaker():
    left, right = mics(0.0, 1.0)
    assert left == right == 0.5
    for bearing, distance in [(0.0, -1.0), (0.0, float("nan")), (float("inf"), 1.0)]:
        with pytest.raises(ValueError):
            mics(bearing, distance)
