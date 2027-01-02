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
ns = _extract("drone/chirp.py", ["bits"], {"np": np})
bits = ns["bits"]

def test_bits_refuses_wrapping_labels():
    y = np.array([0, 1, 0, 1])
    assert bits(y, y) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        bits(np.array([0, -1]), np.array([0, 1]))
    with pytest.raises(ValueError):
        bits(y, np.array([0, 1, 0, -1]))
    with pytest.raises(ValueError):
        bits(y, np.array([0, 1]))
